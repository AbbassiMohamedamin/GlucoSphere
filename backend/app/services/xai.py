"""Explainable AI for the risk score: why it is what it is, and what would move it.

Three views, each honest about what it can and cannot claim:

* **Drivers** - per-patient SHAP values from the lifestyle ensemble. The four
  members do not share an output scale (the forest attributes probability, the
  boosters log-odds), so the averaged values are shown as *relative* influence
  and direction, never as "percentage points".
* **What-if** - the real model re-run with some answers changed. Exact, but it
  shows what the model computes, not a guaranteed health effect.
* **Suggestions** - each realistic healthy change, scored the same way.

Survey data carries reverse causation: people already diagnosed often eat less
sugar and fewer calories, because they were told to. The model learns that, so
a healthy change can *raise* its score. We never turn that into advice to do the
unhealthy thing; such a feature is flagged ``confounded`` and explained instead.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import nhanes_mapping as nm

from app.ml.registry import registry

logger = logging.getLogger(__name__)

YES, NO = nm.YES, nm.NO


@dataclass(frozen=True)
class Lever:
    """One answer a person can realistically change."""

    feature: str
    label: str
    kind: str  # "number" | "yesno"
    unit: str
    minimum: float
    maximum: float
    step: float
    healthy: str  # "down" | "up" | "yes" | "no"
    suggestion: str  # plain-language action, with {target}

    def target(self, current: float | None) -> float | None:
        """A realistic healthy goal from the current value, or None if met."""
        if self.kind == "yesno":
            want = YES if self.healthy == "yes" else NO
            return None if current == want else want
        if current is None:
            return None
        goals = {
            "bmi": max(24.9, current - 2.0),
            "waist_cm": max(80.0, current - 5.0),
            "systolic_bp": max(120.0, current - 10.0),
            "diastolic_bp": max(80.0, current - 5.0),
            "sugar_g": max(25.0, current * 0.75),
            "fiber_g": min(35.0, current + 10.0),
            "calories": max(1600.0, current * 0.85),
        }
        goal = goals.get(self.feature)
        if goal is None:
            return None
        goal = round(goal / self.step) * self.step
        better = goal < current if self.healthy == "down" else goal > current
        return goal if better else None


LEVERS: tuple[Lever, ...] = (
    Lever("bmi", "Body mass index", "number", "kg/m²", 15, 60, 0.5, "down",
          "Bring your BMI down to {target}"),
    Lever("waist_cm", "Waist size", "number", "cm", 50, 160, 1, "down",
          "Reduce your waist to {target} cm"),
    Lever("systolic_bp", "Blood pressure (upper)", "number", "mmHg", 90, 200, 1, "down",
          "Lower your upper blood pressure to {target} mmHg"),
    Lever("diastolic_bp", "Blood pressure (lower)", "number", "mmHg", 50, 120, 1, "down",
          "Lower your lower blood pressure to {target} mmHg"),
    Lever("vigorous_recreation", "Regular exercise", "yesno", "", 0, 0, 0, "yes",
          "Exercise hard enough to breathe heavily, most weeks"),
    Lever("fiber_g", "Fibre eaten per day", "number", "g", 0, 60, 1, "up",
          "Eat {target} g of fibre a day"),
    Lever("sugar_g", "Sugar eaten per day", "number", "g", 0, 300, 5, "down",
          "Cut sugar to {target} g a day"),
    Lever("calories", "Calories per day", "number", "kcal", 800, 5000, 50, "down",
          "Eat about {target} kcal a day"),
)
LEVERS_BY_FEATURE = {lever.feature: lever for lever in LEVERS}

#: Plain names for every input the model can attribute to.
NAMES = {
    "age": "Your age", "gender": "Sex", "ethnicity": "Background",
    "family_diabetes": "Family history of diabetes", "bmi": "Body mass index",
    "waist_cm": "Waist size", "waist_bmi_ratio": "Waist compared with weight",
    "bmi_x_age": "Weight and age together", "bp_x_age": "Blood pressure and age together",
    "has_hypertension": "Diagnosed high blood pressure",
    "systolic_bp": "Blood pressure (upper)", "diastolic_bp": "Blood pressure (lower)",
    "calories": "Calories eaten", "sugar_g": "Sugar eaten",
    "sugar_per_cal": "Share of calories from sugar", "fiber_g": "Fibre eaten",
    "vigorous_work": "Physically active work", "vigorous_recreation": "Regular exercise",
    "sleep_trouble": "Sleep problems", "ever_smoked": "Ever smoked",
    "weight_perception": "How you see your weight", "heart_failure": "Heart failure",
    "coronary_disease": "Heart disease", "poverty_ratio": "Household income",
    "bmi_category": "Weight range", "age_group": "Age group",
    "bp_category": "Blood pressure range",
}

#: Inputs built from other answers rather than asked directly.
DERIVED = {
    "bmi_x_age": ("bmi", "age"), "bp_x_age": ("systolic_bp", "age"),
    "waist_bmi_ratio": ("waist_cm", "bmi"), "sugar_per_cal": ("sugar_g", "calories"),
    "bmi_category": ("bmi",), "age_group": ("age",), "bp_category": ("systolic_bp",),
}

UNMODIFIABLE = {"age", "gender", "ethnicity", "family_diabetes", "age_group"}


def _display(feature: str, value: Any) -> str | None:
    """A stored value as the person would recognise it."""
    if value is None:
        return None
    question = nm.QUESTIONS_BY_FEATURE.get(feature)
    if question is not None and question.options:
        for label, code in question.options:
            try:
                if code is not None and float(code) == float(value):
                    return label
            except (TypeError, ValueError):
                continue
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    unit = question.unit if question is not None and question.unit else ""
    text = f"{number:.1f}".rstrip("0").rstrip(".")
    return f"{text} {unit}".strip()


def _score(values: dict[str, Any]) -> float:
    return float(registry.predict_sync("lifestyle", values, explain=False)["probability"])


def _band(probability: float, threshold: float) -> str:
    # One band rule for the whole app.
    return registry._band(probability, threshold)


def _clean_overrides(overrides: dict[str, Any]) -> dict[str, float]:
    clean: dict[str, float] = {}
    for feature, raw in overrides.items():
        lever = LEVERS_BY_FEATURE.get(feature)
        if lever is None:
            raise ValueError(f"{feature!r} cannot be changed in the simulator")
        value = float(raw)
        if lever.kind == "yesno":
            if value not in (YES, NO):
                raise ValueError(f"{feature!r} must be Yes (1) or No (2)")
        else:
            value = min(lever.maximum, max(lever.minimum, value))
        clean[feature] = value
    return clean


def what_if(values: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Re-run the model with some answers changed. Nothing is stored."""
    threshold = float(registry.package("lifestyle")["best_threshold"])
    before = _score(values)
    after = _score({**values, **_clean_overrides(overrides)})
    return {
        "before": before,
        "after": after,
        "change": after - before,
        "band": _band(after, threshold),
        "threshold": threshold,
    }


def explain(values: dict[str, Any]) -> dict[str, Any]:
    """Everything the "Why this score?" page shows."""
    package = registry.package("lifestyle")
    threshold = float(package["best_threshold"])
    result = registry.predict_sync("lifestyle", values, explain=False)
    probability = float(result["probability"])

    # One SHAP pass, with more rows than the dashboard keeps.
    drivers: list[dict[str, Any]] = []
    try:
        import explain as explain_mod

        from app.ml import features as feat

        frame = feat.build_frame(values, "lifestyle", package)
        drivers = explain_mod.attribute_one(package, frame, top_n=12)
    except Exception:
        logger.exception("attribution failed")
    shap_ok = any(d.get("method") == "shap" for d in drivers)

    largest = max((abs(d["shap"]) for d in drivers), default=0.0) or 1.0
    driver_rows = []
    for d in drivers:
        feature = d["feature"]
        sources = DERIVED.get(feature, (feature,))
        answered = all(values.get(s) is not None for s in sources)
        driver_rows.append({
            "feature": feature,
            "label": NAMES.get(feature, feature.replace("_", " ")),
            "direction": d["direction"],
            "strength": round(abs(d["shap"]) / largest, 3),
            "value": (None if feature in DERIVED
                      else _display(feature, values.get(feature))),
            "answered": answered,
            "derived_from": ([NAMES.get(s, s) for s in sources]
                             if feature in DERIVED else []),
            "modifiable": not set(sources) <= UNMODIFIABLE,
        })

    # Suggestions: score each realistic healthy change on its own.
    suggestions, confounded = [], []
    simulator = []
    for lever in LEVERS:
        current = values.get(lever.feature)
        current_f = float(current) if current is not None else None
        simulator.append({
            "feature": lever.feature, "label": lever.label, "kind": lever.kind,
            "unit": lever.unit, "min": lever.minimum, "max": lever.maximum,
            "step": lever.step, "healthy": lever.healthy, "current": current_f,
            "answered": current is not None,
        })
        goal = lever.target(current_f)
        if goal is None:
            continue
        after = _score({**values, lever.feature: goal})
        change = after - probability
        shown = "Yes" if goal == YES else "No" if lever.kind == "yesno" else (
            f"{goal:.1f}".rstrip("0").rstrip("."))
        row = {
            "feature": lever.feature, "label": lever.label,
            "action": lever.suggestion.format(target=shown),
            "current": _display(lever.feature, current), "target": goal,
            "after": after, "change": change,
        }
        if change <= -0.001:
            suggestions.append(row)
        elif change >= 0.001:
            confounded.append(lever.feature)
    suggestions.sort(key=lambda r: r["change"])

    combined = None
    if len(suggestions) > 1:
        all_changes = {r["feature"]: r["target"] for r in suggestions}
        after = _score({**values, **all_changes})
        combined = {"after": after, "change": after - probability,
                    "count": len(suggestions)}

    importance = registry.information_values("lifestyle")
    global_rows = sorted(importance.items(), key=lambda kv: kv[1], reverse=True)[:10]

    return {
        "probability": probability,
        "threshold": threshold,
        "band": result["band"],
        "base_rate": 0.129,
        "method": "shap" if shap_ok else "importance",
        "drivers": driver_rows,
        "suggestions": suggestions[:5],
        "combined": combined,
        "confounded": [{"feature": f, "label": LEVERS_BY_FEATURE[f].label}
                       for f in confounded],
        "simulator": simulator,
        "missing": [NAMES.get(f, f) for f in result.get("missing_features", [])],
        "global_importance": [
            {"feature": f, "label": NAMES.get(f, f), "value": round(v, 3)}
            for f, v in global_rows
        ],
        "model": {
            "name": "Lifestyle risk model",
            "kind": "An average of four decision-tree models (random forest, "
                    "gradient boosting, XGBoost, LightGBM)",
            "data": "NHANES, a US national health survey: 5,592 adults aged 20+",
            "target": "Whether a doctor had ever told the person they have diabetes",
            "inputs": "Your answers only. No blood tests.",
            "auc": package.get("test_roc_auc"),
            "recall": (package.get("metrics") or {}).get("test_recall", 0.854),
            "precision": (package.get("metrics") or {}).get("test_precision", 0.333),
            "threshold": threshold,
            "trained_at": package.get("trained_at"),
            "explainer": "SHAP (TreeExplainer), averaged over the four models",
            "limits": [
                "It finds about 85 of every 100 people who have diabetes, but about "
                "2 in 3 people it flags as high do not have it.",
                "It learned from a US survey, so it may be less accurate for other "
                "populations.",
                "It shows patterns, not causes. Some answers look protective only "
                "because people who already have diabetes changed their habits or "
                "weight after being diagnosed.",
                "It is a screening aid. Only a blood test (HbA1c or fasting glucose) "
                "can diagnose diabetes.",
            ],
        },
    }
