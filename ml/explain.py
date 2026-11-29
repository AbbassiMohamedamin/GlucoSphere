"""Turn a trained risk model into per-question information values.

Output feeds two things:

* ``Question.information_value`` in Neo4j, which drives which question the
  profile bot asks next.
* the "what is driving your risk" panel, via :func:`attribute_one`.

Three steps matter and each is easy to get wrong:

1. ``shap.TreeExplainer`` does not accept a ``VotingClassifier``. Every member
   here (RF, GB, XGB, LGBM) *is* a tree model, so we explain each separately and
   average with equal weights - which is exactly what ``voting="soft"`` does to
   their probabilities.
2. One-hot columns must be **summed** back onto their parent feature. Without
   that a four-level categorical is split across four columns and systematically
   ranked below a single numeric column of the same real importance.
3. Derived features must be credited back to the features a user can actually
   answer. ``hba1c_x_waist`` is not a question; its importance belongs to
   ``hba1c`` and ``waist_cm``, split evenly. Otherwise the engine ranks a
   question by only part of what answering it unlocks.
"""

from __future__ import annotations

import argparse
import json
import pickle
from pathlib import Path
from typing import Any

import build_dataset
import nhanes_mapping as nm
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
#: SHAP on 4 tree ensembles is quadratic-ish in rows; this is plenty for ranking.
SAMPLE_ROWS = 400


# --------------------------------------------------------------------------- #
# Column -> source feature
# --------------------------------------------------------------------------- #


#: ColumnTransformer prefixes its output when verbose_feature_names_out is on,
#: which the shipped pickles leave at its default. Ours turns it off, so both
#: spellings have to resolve.
_TRANSFORMER_PREFIXES = ("num__", "cat__", "remainder__")


def parent_of(encoded_column: str, raw_features: list[str]) -> str | None:
    """Map an encoded column name back to the raw feature that produced it.

    ``cat__hba1c_category_Pre-diabetic`` -> ``hba1c_category``; ``bmi`` -> ``bmi``.
    Longest match wins so ``bmi_category_Obese`` never resolves to ``bmi``.
    """
    name = encoded_column
    for prefix in _TRANSFORMER_PREFIXES:
        if name.startswith(prefix):
            name = name[len(prefix):]
            break
    if name in raw_features:
        return name
    candidates = [f for f in raw_features if name.startswith(f"{f}_")]
    return max(candidates, key=len) if candidates else None


def credit_to_askable(scores: dict[str, float], tier: nm.Tier) -> dict[str, float]:
    """Push derived and binned features onto the questions that supply them."""
    out: dict[str, float] = {}

    def add(feature: str, value: float) -> None:
        out[feature] = out.get(feature, 0.0) + value

    for name, value in scores.items():
        if value <= 0:
            continue
        derived = nm.DERIVED_BY_NAME.get(name)
        if derived is not None:
            share = value / len(derived.parents)
            for parent in derived.parents:
                add(parent, share)
            continue
        binned = nm.BINS_BY_NAME.get(name)
        if binned is not None:
            add(binned.source, value)
            continue
        add(name, value)

    # Drop anything nobody can be asked (e.g. the dead on_diabetes_med).
    askable = set(nm.askable_features(tier))
    return {k: v for k, v in out.items() if k in askable}


def normalise(scores: dict[str, float]) -> dict[str, float]:
    if not scores:
        return {}
    largest = max(scores.values())
    if largest <= 0:
        return {k: 0.0 for k in scores}
    return {k: round(v / largest, 6) for k, v in scores.items()}


# --------------------------------------------------------------------------- #
# SHAP
# --------------------------------------------------------------------------- #


def shap_by_encoded_column(
    package: dict[str, Any], matrix: np.ndarray, columns: list[str]
) -> tuple[dict[str, float], str]:
    """Mean |SHAP| per encoded column, averaged over the ensemble members.

    Returns the scores and which method produced them, so callers can report
    honestly whether SHAP or the fallback was used.
    """
    try:
        import shap
    except ImportError:
        return {}, "unavailable"

    model = package["model"]
    members = (
        [est for _, est in model.named_estimators_.items()]
        if hasattr(model, "named_estimators_") else [model]
    )

    collected: list[np.ndarray] = []
    for member in members:
        try:
            explainer = shap.TreeExplainer(member)
            values = explainer.shap_values(matrix, check_additivity=False)
        except Exception as exc:
            print(f"[shap] skipping {type(member).__name__}: {exc}")
            continue
        values = np.asarray(values)
        # Binary tree models return either (n, k) or (n, k, 2) / a 2-list.
        if values.ndim == 3:
            values = values[..., 1]
        elif values.ndim == 1:
            continue
        collected.append(np.abs(values).mean(axis=0))

    if not collected:
        return {}, "failed"
    mean_abs = np.mean(np.vstack(collected), axis=0)
    return dict(zip(columns, (float(v) for v in mean_abs), strict=False)), "shap"


def importances_by_encoded_column(
    package: dict[str, Any], columns: list[str]
) -> tuple[dict[str, float], str]:
    """Fallback: mean of the members' normalised ``feature_importances_``."""
    model = package["model"]
    members = (
        [est for _, est in model.named_estimators_.items()]
        if hasattr(model, "named_estimators_") else [model]
    )
    stacked: list[np.ndarray] = []
    for member in members:
        raw = getattr(member, "feature_importances_", None)
        if raw is None:
            continue
        raw = np.asarray(raw, dtype=float)
        total = raw.sum()
        stacked.append(raw / total if total > 0 else raw)
    if not stacked:
        return {}, "failed"
    mean = np.mean(np.vstack(stacked), axis=0)
    scores = dict(zip(columns, (float(v) for v in mean), strict=False))
    return scores, "feature_importances"


# --------------------------------------------------------------------------- #
# Per-patient attribution (used live by the API)
# --------------------------------------------------------------------------- #


#: Building a TreeExplainer walks every tree, which dominates the cost of a
#: single attribution. Models are loaded once per process, so cache by identity.
_EXPLAINERS: dict[int, Any] = {}


def _explainer(shap: Any, member: Any) -> Any:
    key = id(member)
    if key not in _EXPLAINERS:
        _EXPLAINERS[key] = shap.TreeExplainer(member)
    return _EXPLAINERS[key]


def attribute_one(
    package: dict[str, Any], row: pd.DataFrame, top_n: int = 8
) -> list[dict[str, Any]]:
    """Top drivers for a single patient, as ``DRIVEN_BY`` edge payloads.

    Signed: a positive value pushed this patient's risk up, negative pulled it
    down. Falls back to global importances if SHAP is unavailable, in which case
    ``direction`` is reported as ``"unknown"`` rather than guessed.
    """
    preprocessor = package["preprocessor"]
    columns = list(preprocessor.get_feature_names_out())
    raw_features = list(package["num_features"]) + list(package["cat_features"])
    matrix = preprocessor.transform(row)

    signed: dict[str, float] = {}
    method = "failed"
    try:
        import shap

        model = package["model"]
        members = (
            [est for _, est in model.named_estimators_.items()]
            if hasattr(model, "named_estimators_") else [model]
        )
        collected: list[np.ndarray] = []
        for member in members:
            try:
                values = np.asarray(
                    _explainer(shap, member).shap_values(
                        matrix, check_additivity=False
                    )
                )
            except Exception:
                continue
            if values.ndim == 3:
                values = values[..., 1]
            collected.append(values[0])
        if collected:
            averaged = np.mean(np.vstack(collected), axis=0)
            signed = dict(zip(columns, averaged, strict=False))
            method = "shap"
    except ImportError:
        pass

    if not signed:
        signed, method = importances_by_encoded_column(package, columns)

    # Aggregate to parents, keeping the sign of the dominant contribution.
    totals: dict[str, float] = {}
    for column, value in signed.items():
        parent = parent_of(column, raw_features)
        if parent is None:
            continue
        totals[parent] = totals.get(parent, 0.0) + float(value)

    ranked = sorted(totals.items(), key=lambda kv: abs(kv[1]), reverse=True)[:top_n]
    return [
        {
            "feature": feature,
            "shap": round(float(value), 6),
            "direction": (
                "unknown" if method != "shap"
                else "increases" if value > 0 else "decreases"
            ),
            "rank": index + 1,
            "method": method,
        }
        for index, (feature, value) in enumerate(ranked)
    ]


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #


def run(tier: nm.Tier, model_path: Path, out_path: Path) -> dict[str, Any]:
    with model_path.open("rb") as handle:
        package = pickle.load(handle)

    preprocessor = package["preprocessor"]
    columns = list(preprocessor.get_feature_names_out())
    raw_features = list(package["num_features"]) + list(package["cat_features"])

    frame = build_dataset.build(tier, nm.MIN_AGE)
    sample = frame[raw_features].sample(
        min(SAMPLE_ROWS, len(frame)), random_state=0
    )
    caps = package.get("outlier_caps") or {}
    if caps:
        import train_lifestyle

        sample = train_lifestyle.apply_outlier_caps(sample, caps)
    matrix = preprocessor.transform(sample)

    per_column, method = shap_by_encoded_column(package, matrix, columns)
    if not per_column:
        print(f"[shap] {method}; falling back to feature_importances_")
        per_column, method = importances_by_encoded_column(package, columns)
    print(f"[method] {method}")

    # Sum one-hot columns onto their parent raw feature.
    per_raw: dict[str, float] = {}
    for column, value in per_column.items():
        parent = parent_of(column, raw_features)
        if parent is None:
            print(f"[warn] unmapped encoded column: {column}")
            continue
        per_raw[parent] = per_raw.get(parent, 0.0) + value

    per_question = normalise(credit_to_askable(per_raw, tier))

    payload = {
        "tier": tier,
        "method": method,
        "model_path": str(model_path.relative_to(ROOT)).replace("\\", "/"),
        "model_trained_at": package.get("trained_at"),
        "sample_rows": int(len(sample)),
        "raw_feature_importance": normalise(per_raw),
        "question_information_value": per_question,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(f"[out] {out_path}")
    print("[top questions]")
    for feature, value in sorted(
        per_question.items(), key=lambda kv: kv[1], reverse=True
    )[:15]:
        question = nm.QUESTIONS_BY_FEATURE.get(feature)
        label = question.code if question else feature
        print(f"  {value:.3f}  {label}")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", choices=["lifestyle", "clinical"],
                        default="lifestyle")
    parser.add_argument("--model", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    default_model = {
        "lifestyle": ROOT / "models" / "lifestyle" / "lifestyle_model.pkl",
        "clinical": ROOT / "models" / "clinical" / "diabetes_model_v3.pkl",
    }[args.tier]
    model_path = args.model or default_model
    out_path = args.out or model_path.with_name("feature_importance.json")
    run(args.tier, model_path, out_path)


if __name__ == "__main__":
    main()
