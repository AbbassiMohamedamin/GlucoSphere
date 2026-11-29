"""Train the lab-free lifestyle risk model.

This is the score the dashboard tracks. It exists because the shipped clinical
model (``diabetes_model_v3.pkl``) cannot do that job: HbA1c and its one-hot
categories carry roughly 45% of its importance, so with no lab values the
imputer pins half the signal to "healthy" and every user collapses to the base
rate. See docs/MODELS.md.

The artefact is pickled in the **same dict shape** as the shipped pickles so the
API loads both tiers through one code path:

    {model, preprocessor, num_features, cat_features, feature_names,
     best_threshold, test_roc_auc, test_f1, ...}

Unlike the shipped pickles this one also stores ``outlier_caps`` and
``trained_at``/``versions``, so inference can reproduce training-time clipping
and we can tell when an artefact predates a dependency bump.
"""

from __future__ import annotations

import argparse
import json
import pickle
import platform
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import build_dataset
import nhanes_mapping as nm
import numpy as np
import pandas as pd
import sklearn
from lightgbm import LGBMClassifier
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    GradientBoostingClassifier,
    RandomForestClassifier,
    VotingClassifier,
)
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parent.parent
RANDOM_STATE = 42
#: The shipped pickles chose the highest threshold still achieving this recall.
#: Keeping the convention makes the two tiers comparable in the UI.
TARGET_RECALL = 0.85


# --------------------------------------------------------------------------- #
# Preprocessing
# --------------------------------------------------------------------------- #


def fit_outlier_caps(
    frame: pd.DataFrame, columns: list[str], lower: float = 0.01, upper: float = 0.99
) -> dict[str, tuple[float, float]]:
    """Learn 1%/99% clipping bounds on the training split only.

    The shipped models capped outliers but never saved the quantiles, so their
    inference path cannot reproduce it. We save them.
    """
    caps: dict[str, tuple[float, float]] = {}
    for col in columns:
        series = pd.to_numeric(frame[col], errors="coerce").dropna()
        if series.empty:
            continue
        caps[col] = (float(series.quantile(lower)), float(series.quantile(upper)))
    return caps


def apply_outlier_caps(
    frame: pd.DataFrame, caps: dict[str, tuple[float, float]]
) -> pd.DataFrame:
    out = frame.copy()
    for col, (low, high) in caps.items():
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce").clip(low, high)
    return out


def build_preprocessor(num: list[str], cat: list[str]) -> ColumnTransformer:
    """Mirror the shipped pickles' preprocessing so serving code is shared."""
    numeric = Pipeline([
        ("impute", SimpleImputer(strategy="median")),
        ("scale", StandardScaler()),
    ])
    categorical = Pipeline([
        ("impute", SimpleImputer(strategy="most_frequent")),
        ("encode", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])
    return ColumnTransformer(
        [("num", numeric, num), ("cat", categorical, cat)],
        remainder="drop",
        verbose_feature_names_out=False,
    )


# --------------------------------------------------------------------------- #
# Estimators
# --------------------------------------------------------------------------- #


def build_ensemble(pos_weight: float) -> VotingClassifier:
    """Soft-voting ensemble, each member told about the 12.9% positive rate.

    The shipped v3 ensemble used no class weighting at all, which is part of why
    it needed a 0.33 threshold to reach usable recall.
    """
    return VotingClassifier(
        estimators=[
            ("rf", RandomForestClassifier(
                n_estimators=400, max_depth=14, min_samples_leaf=3,
                class_weight="balanced_subsample",
                random_state=RANDOM_STATE, n_jobs=-1,
            )),
            ("gb", GradientBoostingClassifier(
                n_estimators=300, learning_rate=0.05, max_depth=3,
                min_samples_split=5, subsample=0.8, random_state=RANDOM_STATE,
            )),
            ("xgb", XGBClassifier(
                n_estimators=400, learning_rate=0.05, max_depth=5,
                subsample=0.8, colsample_bytree=0.7,
                scale_pos_weight=pos_weight, reg_lambda=1.0,
                eval_metric="logloss", random_state=RANDOM_STATE, n_jobs=-1,
            )),
            ("lgb", LGBMClassifier(
                n_estimators=400, learning_rate=0.05, num_leaves=31,
                min_child_samples=20, subsample=0.8, colsample_bytree=0.7,
                class_weight="balanced", random_state=RANDOM_STATE,
                n_jobs=-1, verbose=-1,
            )),
        ],
        voting="soft",
        n_jobs=None,  # members already parallelise; nesting oversubscribes CPUs
    )


# --------------------------------------------------------------------------- #
# Threshold
# --------------------------------------------------------------------------- #


def pick_threshold(
    y_true: np.ndarray, probabilities: np.ndarray, target_recall: float
) -> tuple[float, dict[str, float]]:
    """Highest threshold that still reaches ``target_recall``.

    A screening tool should rather over-refer than miss cases, so recall is the
    constraint and precision is whatever it is. Falls back to best-F1 if the
    recall floor is unreachable.
    """
    grid = np.linspace(0.02, 0.95, 187)
    feasible = [
        t for t in grid
        if recall_score(y_true, probabilities >= t) >= target_recall
    ]
    if feasible:
        chosen = float(max(feasible))
    else:
        chosen = float(max(grid, key=lambda t: f1_score(y_true, probabilities >= t)))
    predicted = probabilities >= chosen
    return chosen, {
        "recall": float(recall_score(y_true, predicted)),
        "precision": float(precision_score(y_true, predicted, zero_division=0)),
        "f1": float(f1_score(y_true, predicted)),
    }


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #


def train(tier: nm.Tier = "lifestyle", out_path: Path | None = None) -> dict[str, Any]:
    num, cat = nm.numeric_features(tier), nm.categorical_features(tier)
    frame = build_dataset.build(tier, nm.MIN_AGE)
    print(f"[data] {build_dataset.summarise(frame)}")

    features = frame[num + cat]
    target = frame[nm.TARGET_NAME].to_numpy()

    x_train, x_test, y_train, y_test = train_test_split(
        features, target, test_size=0.2, stratify=target, random_state=RANDOM_STATE
    )

    # Caps are fitted on the training split only - fitting them on everything
    # would leak test-set distribution into training.
    caps = fit_outlier_caps(x_train, num)
    x_train, x_test = apply_outlier_caps(x_train, caps), apply_outlier_caps(x_test, caps)

    preprocessor = build_preprocessor(num, cat)
    xt_train = preprocessor.fit_transform(x_train)
    xt_test = preprocessor.transform(x_test)

    pos_weight = float((y_train == 0).sum() / max((y_train == 1).sum(), 1))
    model = build_ensemble(pos_weight)

    print("[cv] 5-fold stratified ROC AUC on the training split...")
    cv_scores = cross_val_score(
        model, xt_train, y_train, cv=StratifiedKFold(5, shuffle=True,
                                                     random_state=RANDOM_STATE),
        scoring="roc_auc", n_jobs=1,
    )
    print(f"[cv] {cv_scores.mean():.4f} +/- {cv_scores.std():.4f}")

    print("[fit] training the ensemble on the full training split...")
    model.fit(xt_train, y_train)

    probabilities = model.predict_proba(xt_test)[:, 1]
    threshold, at_threshold = pick_threshold(y_test, probabilities, TARGET_RECALL)

    metrics = {
        "cv_roc_auc_mean": float(cv_scores.mean()),
        "cv_roc_auc_std": float(cv_scores.std()),
        "test_roc_auc": float(roc_auc_score(y_test, probabilities)),
        "test_average_precision": float(average_precision_score(y_test, probabilities)),
        "test_brier": float(brier_score_loss(y_test, probabilities)),
        "test_f1": at_threshold["f1"],
        "test_recall": at_threshold["recall"],
        "test_precision": at_threshold["precision"],
        "positive_rate": float(target.mean()),
        "n_train": int(len(y_train)),
        "n_test": int(len(y_test)),
    }
    for key, value in metrics.items():
        print(f"[metric] {key} = {value:.4f}" if isinstance(value, float)
              else f"[metric] {key} = {value}")
    print(f"[metric] best_threshold = {threshold:.4f} (recall floor {TARGET_RECALL})")

    package: dict[str, Any] = {
        # --- the shape the shipped pickles use, so serving code is shared --- #
        "model": model,
        "preprocessor": preprocessor,
        "num_features": num,
        "cat_features": cat,
        "feature_names": list(preprocessor.get_feature_names_out()),
        "best_threshold": threshold,
        "test_roc_auc": metrics["test_roc_auc"],
        "test_f1": metrics["test_f1"],
        # --- additions the shipped pickles lack ----------------------------- #
        "tier": tier,
        "outlier_caps": caps,
        "metrics": metrics,
        "target": {
            "code": nm.TARGET_CODE,
            "definition": "self-reported physician diagnosis of diabetes "
                          "(NHANES DIQ010 == 1)",
            "min_age": nm.MIN_AGE,
        },
        "excludes_labs": tier == "lifestyle",
        "trained_at": datetime.now(UTC).isoformat(),
        "versions": {
            "python": platform.python_version(),
            "scikit-learn": sklearn.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
    }

    out_path = out_path or ROOT / "models" / tier / f"{tier}_model.pkl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as handle:
        pickle.dump(package, handle, protocol=pickle.HIGHEST_PROTOCOL)
    print(f"[out] {out_path} ({out_path.stat().st_size / 1e6:.1f} MB)")

    metrics_path = out_path.with_name("metrics.json")
    metrics_path.write_text(
        json.dumps({"tier": tier, "best_threshold": threshold, **metrics}, indent=2),
        encoding="utf-8",
    )
    print(f"[out] {metrics_path}")
    return package


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", choices=["lifestyle", "clinical"],
                        default="lifestyle")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    train(args.tier, args.out)


if __name__ == "__main__":
    main()
