"""Single source of truth: NHANES column <-> model feature <-> patient-facing question.

Everything downstream reads this module and nothing else re-declares a feature:

* ``ml/build_dataset.py``        builds training frames from ``source_columns()``.
* ``ml/train_lifestyle.py``      takes its column lists from ``lifestyle_features()``.
* ``backend/app/ml/features.py`` builds inference frames with ``add_engineered()``.
* ``backend/app/graph/seed``     generates the Neo4j question bank from ``QUESTIONS``.
* ``backend/app/schemas``        derives validation ranges from ``FEATURES``.

Keeping one table means a field cannot drift between the trainer, the API and the UI.

Conventions that MUST be preserved (they are baked into the pickled encoders):

* Yes/No answers are NHANES codes: ``1.0`` = Yes, ``2.0`` = No. They are not
  booleans - ``0``/``False`` is not "No", it is not a category at all.
  ``7`` (refused) and ``9`` (do not know) become ``None`` so the imputer handles
  them.
* ``handle_unknown="ignore"`` means a wrong value silently one-hots to all zeros
  instead of raising, and the model then scores a patient on a question it was
  never really given an answer to. Validate before you encode.
* The encoder compares categories numerically, so ``1``, ``1.0`` and ``True``
  are interchangeable; ``"1.0"`` is not. Getting the *value* right is what
  matters, not the Python type.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------- #
# Answer-value conventions
# --------------------------------------------------------------------------- #

YES = 1.0
NO = 2.0
#: NHANES "refused" / "do not know" sentinels -> missing.
MISSING_CODES: tuple[float, ...] = (7.0, 9.0, 77.0, 99.0, 777.0, 999.0)

Tier = Literal["lifestyle", "clinical", "both"]
Kind = Literal["numeric", "categorical"]
AnswerType = Literal["single", "multi", "number", "text"]


# --------------------------------------------------------------------------- #
# Feature specifications
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class FeatureSpec:
    """One raw (asked or measured) model input."""

    name: str
    kind: Kind
    tier: Tier
    nhanes_code: str | None
    source: str | None  # csv stem under data/nhanes/
    unit: str | None = None
    #: inclusive validation bounds for numeric features (observed NHANES range)
    minimum: float | None = None
    maximum: float | None = None
    #: the only values the fitted OneHotEncoder accepts
    categories: tuple[Any, ...] | None = None
    #: value the fitted imputer falls back to, for documentation and fallbacks
    imputer_fallback: Any = None
    description: str = ""


# Raw numeric features ------------------------------------------------------- #

NUMERIC: tuple[FeatureSpec, ...] = (
    FeatureSpec("age", "numeric", "both", "RIDAGEYR", "demographic", "years",
                1, 80, imputer_fallback=29.0,
                description="Age in years at screening (80 is top-coded)."),
    FeatureSpec("poverty_ratio", "numeric", "both", "INDFMPIR", "demographic", "ratio",
                0, 5, imputer_fallback=1.74,
                description="Family income-to-poverty ratio (5 is top-coded)."),
    FeatureSpec("bmi", "numeric", "both", "BMXBMI", "examination", "kg/m2",
                12.1, 82.9, imputer_fallback=24.6,
                description="Body mass index."),
    FeatureSpec("waist_cm", "numeric", "both", "BMXWAIST", "examination", "cm",
                40.2, 177.9, imputer_fallback=87.5,
                description="Waist circumference."),
    FeatureSpec("systolic_bp", "numeric", "both", "BPXSY1", "examination", "mmHg",
                66, 228, imputer_fallback=116.0,
                description="Systolic blood pressure, first reading."),
    FeatureSpec("diastolic_bp", "numeric", "both", "BPXDI1", "examination", "mmHg",
                0, 122, imputer_fallback=66.0,
                description="Diastolic blood pressure, first reading."),
    FeatureSpec("calories", "numeric", "both", "DR1TKCAL", "diet", "kcal/day",
                117, 12108, imputer_fallback=1813.0,
                description="Energy intake, 24-hour recall."),
    FeatureSpec("sugar_g", "numeric", "both", "DR1TSUGR", "diet", "g/day",
                0.13, 1115.5, imputer_fallback=95.595,
                description="Total sugars, 24-hour recall."),
    FeatureSpec("fiber_g", "numeric", "both", "DR1TFIBE", "diet", "g/day",
                0, 136.3, imputer_fallback=13.5,
                description="Dietary fibre, 24-hour recall."),
    # --- clinical tier only: these require a lab panel --------------------- #
    FeatureSpec("hba1c", "numeric", "clinical", "LBXGH", "labs", "%",
                3.5, 17.5, imputer_fallback=5.2,
                description="Glycohaemoglobin (HbA1c)."),
    FeatureSpec("total_cholesterol", "numeric", "clinical", "LBXTC", "labs", "mg/dL",
                69, 813, imputer_fallback=175.0,
                description="Total cholesterol."),
    FeatureSpec("creatinine", "numeric", "clinical", "LBXSCR", "labs", "mg/dL",
                0.29, 17.41, imputer_fallback=0.82,
                description="Serum creatinine."),
    FeatureSpec("uric_acid", "numeric", "clinical", "LBXSUA", "labs", "mg/dL",
                0.7, 12.4, imputer_fallback=5.2,
                description="Serum uric acid."),
)

# Raw categorical features --------------------------------------------------- #

_YN: tuple[float, float] = (YES, NO)

CATEGORICAL: tuple[FeatureSpec, ...] = (
    FeatureSpec("gender", "categorical", "both", "RIAGENDR", "demographic",
                categories=(1, 2), imputer_fallback=2,
                description="1 = Male, 2 = Female."),
    FeatureSpec("ethnicity", "categorical", "both", "RIDRETH3", "demographic",
                categories=(1, 2, 3, 4, 6, 7), imputer_fallback=3,
                description="NHANES race / Hispanic origin (no category 5)."),
    FeatureSpec("has_hypertension", "categorical", "both", "BPQ020", "questionnaire",
                categories=_YN, imputer_fallback=NO,
                description="Ever told you had high blood pressure."),
    FeatureSpec("ever_smoked", "categorical", "both", "SMQ020", "questionnaire",
                categories=_YN, imputer_fallback=NO,
                description="Smoked at least 100 cigarettes in life."),
    FeatureSpec("vigorous_work", "categorical", "both", "PAQ605", "questionnaire",
                categories=_YN, imputer_fallback=NO,
                description="Work involves vigorous activity."),
    FeatureSpec("weight_perception", "categorical", "both", "WHQ030", "questionnaire",
                categories=(1.0, 2.0, 3.0), imputer_fallback=1.0,
                description="1 = Overweight, 2 = Underweight, 3 = About right."),
    FeatureSpec("heart_failure", "categorical", "both", "MCQ160B", "questionnaire",
                categories=_YN, imputer_fallback=NO,
                description="Ever told you had congestive heart failure."),
    FeatureSpec("coronary_disease", "categorical", "both", "MCQ160C", "questionnaire",
                categories=_YN, imputer_fallback=NO,
                description="Ever told you had coronary heart disease."),
    FeatureSpec("family_diabetes", "categorical", "both", "MCQ300C", "questionnaire",
                categories=_YN, imputer_fallback=NO,
                description="Close relative had diabetes."),
    FeatureSpec("sleep_trouble", "categorical", "both", "SLQ050", "questionnaire",
                categories=_YN, imputer_fallback=NO,
                description="Ever told a doctor you had trouble sleeping."),
    FeatureSpec("vigorous_recreation", "categorical", "both", "PAQ650", "questionnaire",
                categories=_YN, imputer_fallback=NO,
                description="Vigorous recreational activity in a typical week."),
    # --- clinical tier only ------------------------------------------------ #
    FeatureSpec("on_diabetes_med", "categorical", "clinical", "RXDRSC1", "medications",
                categories=(0.0,), imputer_fallback=0.0,
                description="DEAD FEATURE: the fitted encoder only ever saw 0.0. "
                            "Always pass 0.0; never ask the user."),
)

FEATURES: tuple[FeatureSpec, ...] = NUMERIC + CATEGORICAL
BY_NAME: dict[str, FeatureSpec] = {f.name: f for f in FEATURES}


# --------------------------------------------------------------------------- #
# Derived features: computed by the caller, NOT by the fitted ColumnTransformer
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class DerivedSpec:
    name: str
    tier: Tier
    parents: tuple[str, ...]
    fn: Callable[[pd.DataFrame], pd.Series[Any]]
    description: str = ""


def _ratio(num: pd.Series[Any], den: pd.Series[Any], scale: float = 1.0):
    return num / den.replace(0, np.nan) * scale


DERIVED: tuple[DerivedSpec, ...] = (
    DerivedSpec("bmi_x_age", "both", ("bmi", "age"),
                lambda d: d["bmi"] * d["age"]),
    DerivedSpec("bp_x_age", "both", ("systolic_bp", "age"),
                lambda d: d["systolic_bp"] * d["age"]),
    DerivedSpec("sugar_per_cal", "both", ("sugar_g", "calories"),
                lambda d: _ratio(d["sugar_g"], d["calories"], 100.0),
                description="Percent of energy from sugar; note the x100 scale."),
    DerivedSpec("waist_bmi_ratio", "both", ("waist_cm", "bmi"),
                lambda d: _ratio(d["waist_cm"], d["bmi"])),
    # --- clinical tier only ------------------------------------------------ #
    DerivedSpec("hba1c_x_bmi", "clinical", ("hba1c", "bmi"),
                lambda d: d["hba1c"] * d["bmi"]),
    DerivedSpec("chol_x_bmi", "clinical", ("total_cholesterol", "bmi"),
                lambda d: d["total_cholesterol"] * d["bmi"]),
    DerivedSpec("creat_x_age", "clinical", ("creatinine", "age"),
                lambda d: d["creatinine"] * d["age"]),
    DerivedSpec("hba1c_x_waist", "clinical", ("hba1c", "waist_cm"),
                lambda d: d["hba1c"] * d["waist_cm"]),
)

DERIVED_BY_NAME: dict[str, DerivedSpec] = {d.name: d for d in DERIVED}


# --------------------------------------------------------------------------- #
# Binned categoricals: right-closed pd.cut, exactly as fitted
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class BinSpec:
    name: str
    tier: Tier
    source: str
    edges: tuple[float, ...]
    labels: tuple[str, ...]

    def apply(self, frame: pd.DataFrame):
        # A brand-new profile has no BMI or BP yet, so the source column can be
        # entirely None. pd.cut cannot order None, hence the explicit coercion:
        # the value stays missing and the fitted imputer fills the category.
        source = pd.to_numeric(frame[self.source], errors="coerce")
        binned = pd.cut(
            source,
            bins=[0, *self.edges, np.inf],
            labels=list(self.labels),
            right=True,
        ).astype(object)
        # pd.cut yields None (not NaN) outside the bins; normalise so the
        # imputer sees a value it recognises as missing.
        return binned.where(binned.notna(), np.nan)


BINS: tuple[BinSpec, ...] = (
    BinSpec("bmi_category", "both", "bmi", (18.5, 25, 30),
            ("Underweight", "Normal", "Overweight", "Obese")),
    BinSpec("age_group", "both", "age", (30, 45, 60),
            ("<30", "30-45", "45-60", "60+")),
    BinSpec("bp_category", "both", "systolic_bp", (120, 130, 140),
            ("Normal", "Elevated", "Stage1-HTN", "Stage2-HTN")),
    BinSpec("hba1c_category", "clinical", "hba1c", (5.7, 6.4),
            ("Normal", "Pre-diabetic", "Diabetic-range")),
)

BINS_BY_NAME: dict[str, BinSpec] = {b.name: b for b in BINS}


# --------------------------------------------------------------------------- #
# Target
# --------------------------------------------------------------------------- #

TARGET_CODE = "DIQ010"
TARGET_SOURCE = "questionnaire"
TARGET_NAME = "target"
#: Only definite yes/no are kept. 3 = borderline and 7/9 = refused/unknown are
#: dropped, so the label is a self-reported *physician diagnosis*, not a glucose
#: threshold. See docs/MODELS.md for why that matters.
TARGET_KEEP: tuple[float, ...] = (1.0, 2.0)
TARGET_POSITIVE = 1.0
#: The lifestyle model is adults-only: the NHANES questionnaire items above are
#: age-gated, so including minors injects ~30% structural missingness.
MIN_AGE = 20


# --------------------------------------------------------------------------- #
# Patient-facing questions (the Neo4j question bank)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class QuestionSpec:
    code: str
    feature: str | None
    topic: str
    text: str
    answer_type: AnswerType
    tier: Tier
    #: label -> normalized value handed to the model (None = treated as missing)
    options: tuple[tuple[str, Any], ...] = ()
    unit: str | None = None
    minimum: float | None = None
    maximum: float | None = None
    #: days until the answer is considered stale; None = never re-ask
    ttl_days: int | None = None
    #: seeded information value, replaced by SHAP output when available
    default_information_value: float = 0.1
    help_text: str = ""
    alert_on_publish: bool = False
    order_hint: int = 100

    @property
    def option_labels(self) -> list[str]:
        return [label for label, _ in self.options]

    def normalize(self, raw: Any) -> Any:
        """Map a submitted answer onto the value the fitted encoder expects."""
        if raw is None or raw == "":
            return None
        if self.answer_type in ("single", "multi"):
            table = dict(self.options)
            if raw not in table:
                raise ValueError(f"{self.code}: {raw!r} not in {self.option_labels}")
            return table[raw]
        if self.answer_type == "number":
            value = float(raw)
            if self.minimum is not None and value < self.minimum:
                raise ValueError(f"{self.code}: {value} below minimum {self.minimum}")
            if self.maximum is not None and value > self.maximum:
                raise ValueError(f"{self.code}: {value} above maximum {self.maximum}")
            return value
        return None  # free text is recorded but never reaches a feature vector


_YES_NO_NOT_SURE: tuple[tuple[str, Any], ...] = (
    ("Yes", YES),
    ("No", NO),
    ("Not sure", None),
)

#: TTLs grouped by what the answer actually measures.
TTL_NEVER: int | None = None
TTL_WEEK = 7
TTL_MONTH = 30
TTL_QUARTER = 90
TTL_YEAR = 365
TTL_LABS = 180

QUESTIONS: tuple[QuestionSpec, ...] = (
    # --- identity / immutable ---------------------------------------------- #
    QuestionSpec("age", "age", "About you", "How old are you?", "number", "both",
                 unit="years", minimum=18, maximum=80, ttl_days=TTL_YEAR,
                 default_information_value=0.55, order_hint=1),
    QuestionSpec("gender", "gender", "About you", "What is your sex?", "single", "both",
                 options=(("Male", 1), ("Female", 2)), ttl_days=TTL_NEVER,
                 default_information_value=0.20, order_hint=2),
    QuestionSpec("ethnicity", "ethnicity", "About you",
                 "Which background best describes you?", "single", "both",
                 options=(("Mexican American", 1), ("Other Hispanic", 2),
                          ("Non-Hispanic White", 3), ("Non-Hispanic Black", 4),
                          ("Non-Hispanic Asian", 6), ("Other or multiracial", 7)),
                 ttl_days=TTL_NEVER, default_information_value=0.25, order_hint=3,
                 help_text="Diabetes risk differs between population groups."),
    QuestionSpec("family_diabetes", "family_diabetes", "Family history",
                 "Do you have a family history of diabetes?", "single", "both",
                 options=_YES_NO_NOT_SURE, ttl_days=TTL_NEVER,
                 default_information_value=0.75, order_hint=4, alert_on_publish=True,
                 help_text="A parent, brother or sister with diabetes counts."),
    QuestionSpec("ever_smoked", "ever_smoked", "Smoking",
                 "Have you smoked at least 100 cigarettes in your life?",
                 "single", "both", options=_YES_NO_NOT_SURE, ttl_days=TTL_NEVER,
                 default_information_value=0.30, order_hint=20),

    # --- body measurements -------------------------------------------------- #
    QuestionSpec("bmi", "bmi", "Body measurements",
                 "What is your body mass index?", "number", "both",
                 unit="kg/m2", minimum=12, maximum=83, ttl_days=TTL_QUARTER,
                 default_information_value=0.70, order_hint=10,
                 help_text="If you do not know it, enter your height and weight "
                           "and we will work it out."),
    QuestionSpec("waist_cm", "waist_cm", "Body measurements",
                 "What is your waist measurement?", "number", "both",
                 unit="cm", minimum=40, maximum=178, ttl_days=TTL_QUARTER,
                 default_information_value=0.65, order_hint=11,
                 help_text="Measure around your middle, level with your navel."),
    QuestionSpec("weight_perception", "weight_perception", "Body measurements",
                 "How do you consider your weight?", "single", "both",
                 options=(("Overweight", 1.0), ("Underweight", 2.0),
                          ("About right", 3.0)),
                 ttl_days=TTL_QUARTER, default_information_value=0.30, order_hint=12),

    # --- blood pressure ----------------------------------------------------- #
    QuestionSpec("has_hypertension", "has_hypertension", "Blood pressure",
                 "Have you ever been told you have high blood pressure?",
                 "single", "both", options=_YES_NO_NOT_SURE, ttl_days=TTL_YEAR,
                 default_information_value=0.60, order_hint=13),
    QuestionSpec("systolic_bp", "systolic_bp", "Blood pressure",
                 "What was your last systolic (upper) blood pressure reading?",
                 "number", "both", unit="mmHg", minimum=66, maximum=228,
                 ttl_days=TTL_MONTH, default_information_value=0.45, order_hint=14),
    QuestionSpec("diastolic_bp", "diastolic_bp", "Blood pressure",
                 "What was your last diastolic (lower) blood pressure reading?",
                 "number", "both", unit="mmHg", minimum=30, maximum=122,
                 ttl_days=TTL_MONTH, default_information_value=0.30, order_hint=15),

    # --- activity and sleep -------------------------------------------------- #
    QuestionSpec("vigorous_work", "vigorous_work", "Physical activity",
                 "Does your work involve vigorous physical activity?",
                 "single", "both", options=_YES_NO_NOT_SURE, ttl_days=TTL_MONTH,
                 default_information_value=0.25, order_hint=16),
    QuestionSpec("vigorous_recreation", "vigorous_recreation", "Physical activity",
                 "Do you do vigorous recreational activity in a typical week?",
                 "single", "both", options=_YES_NO_NOT_SURE, ttl_days=TTL_MONTH,
                 default_information_value=0.35, order_hint=17),
    QuestionSpec("sleep_trouble", "sleep_trouble", "Sleep",
                 "Have you ever told a doctor you have trouble sleeping?",
                 "single", "both", options=_YES_NO_NOT_SURE, ttl_days=TTL_MONTH,
                 default_information_value=0.30, order_hint=18),

    # --- diet (short TTL: a 24-hour recall goes stale fast) ------------------ #
    QuestionSpec("calories", "calories", "Diet",
                 "Roughly how many calories did you eat yesterday?",
                 "number", "both", unit="kcal", minimum=117, maximum=12108,
                 ttl_days=TTL_WEEK, default_information_value=0.40, order_hint=30),
    QuestionSpec("sugar_g", "sugar_g", "Diet",
                 "Roughly how many grams of sugar did you eat yesterday?",
                 "number", "both", unit="g", minimum=0, maximum=1116,
                 ttl_days=TTL_WEEK, default_information_value=0.50, order_hint=31),
    QuestionSpec("fiber_g", "fiber_g", "Diet",
                 "Roughly how many grams of fibre did you eat yesterday?",
                 "number", "both", unit="g", minimum=0, maximum=137,
                 ttl_days=TTL_WEEK, default_information_value=0.45, order_hint=32),

    # --- other conditions ---------------------------------------------------- #
    QuestionSpec("heart_failure", "heart_failure", "Heart health",
                 "Have you ever been told you had congestive heart failure?",
                 "single", "both", options=_YES_NO_NOT_SURE, ttl_days=TTL_YEAR,
                 default_information_value=0.20, order_hint=40),
    QuestionSpec("coronary_disease", "coronary_disease", "Heart health",
                 "Have you ever been told you had coronary heart disease?",
                 "single", "both", options=_YES_NO_NOT_SURE, ttl_days=TTL_YEAR,
                 default_information_value=0.20, order_hint=41),
    QuestionSpec("poverty_ratio", "poverty_ratio", "Circumstances",
                 "How would you describe your household income?", "single", "both",
                 options=(("Well below average", 0.5), ("Below average", 1.2),
                          ("Around average", 2.0), ("Above average", 3.5),
                          ("Well above average", 5.0)),
                 ttl_days=TTL_YEAR, default_information_value=0.25, order_hint=45,
                 help_text="Used only to compare you with similar households."),

    # --- clinical tier: normally arrive via a medical report ----------------- #
    QuestionSpec("hba1c", "hba1c", "Lab results",
                 "What was your most recent HbA1c result?", "number", "clinical",
                 unit="%", minimum=3.5, maximum=17.5, ttl_days=TTL_LABS,
                 default_information_value=1.00, order_hint=50),
    QuestionSpec("total_cholesterol", "total_cholesterol", "Lab results",
                 "What was your most recent total cholesterol result?",
                 "number", "clinical", unit="mg/dL", minimum=69, maximum=813,
                 ttl_days=TTL_LABS, default_information_value=0.40, order_hint=51),
    QuestionSpec("creatinine", "creatinine", "Lab results",
                 "What was your most recent serum creatinine result?",
                 "number", "clinical", unit="mg/dL", minimum=0.29, maximum=17.41,
                 ttl_days=TTL_LABS, default_information_value=0.25, order_hint=52),
    QuestionSpec("uric_acid", "uric_acid", "Lab results",
                 "What was your most recent serum uric acid result?",
                 "number", "clinical", unit="mg/dL", minimum=0.7, maximum=12.4,
                 ttl_days=TTL_LABS, default_information_value=0.25, order_hint=53),

    # --- profiling questions with no model feature --------------------------- #
    QuestionSpec("diabetes_type", None, "Diabetes type",
                 "Which type of diabetes do you live with?", "single", "both",
                 options=(("Type 1", "type_1"), ("Type 2", "type_2"),
                          ("Gestational", "gestational"),
                          ("Prediabetes", "prediabetes"),
                          ("Not diagnosed", "none")),
                 ttl_days=TTL_YEAR, default_information_value=0.15, order_hint=5),
    QuestionSpec("monitoring", None, "Glucose monitoring",
                 "How do you check your glucose?", "single", "both",
                 options=(("Finger-prick meter", "meter"),
                          ("Continuous monitor (CGM)", "cgm"),
                          ("I do not check", "none")),
                 ttl_days=TTL_QUARTER, default_information_value=0.10, order_hint=6),
    QuestionSpec("treatment", None, "Treatment",
                 "What is your current treatment?", "single", "both",
                 options=(("Lifestyle only", "lifestyle"), ("Tablets", "tablets"),
                          ("Insulin", "insulin"), ("Not sure", None)),
                 ttl_days=TTL_QUARTER, default_information_value=0.10, order_hint=7),
)

QUESTIONS_BY_CODE: dict[str, QuestionSpec] = {q.code: q for q in QUESTIONS}
QUESTIONS_BY_FEATURE: dict[str, QuestionSpec] = {
    q.feature: q for q in QUESTIONS if q.feature
}


# --------------------------------------------------------------------------- #
# Convenience accessors
# --------------------------------------------------------------------------- #


def _in_tier(spec_tier: Tier, tier: Tier) -> bool:
    return spec_tier == "both" or spec_tier == tier


def numeric_features(tier: Tier) -> list[str]:
    """Raw + derived numeric column names, in a stable order."""
    return (
        [f.name for f in NUMERIC if _in_tier(f.tier, tier)]
        + [d.name for d in DERIVED if _in_tier(d.tier, tier)]
    )


def categorical_features(tier: Tier) -> list[str]:
    """Raw + binned categorical column names, in a stable order."""
    return (
        [f.name for f in CATEGORICAL if _in_tier(f.tier, tier)]
        + [b.name for b in BINS if _in_tier(b.tier, tier)]
    )


def lifestyle_features() -> tuple[list[str], list[str]]:
    return numeric_features("lifestyle"), categorical_features("lifestyle")


def clinical_features() -> tuple[list[str], list[str]]:
    return numeric_features("clinical"), categorical_features("clinical")


def askable_features(tier: Tier) -> list[str]:
    """Features a user can actually supply (excludes derived, binned and dead)."""
    return [
        f.name for f in FEATURES
        if _in_tier(f.tier, tier) and f.name in QUESTIONS_BY_FEATURE
    ]


def source_columns(tier: Tier = "clinical") -> dict[str, list[str]]:
    """NHANES csv stem -> columns to read, including the target."""
    wanted: dict[str, set[str]] = {}
    for spec in FEATURES:
        if spec.source and spec.nhanes_code and _in_tier(spec.tier, tier):
            wanted.setdefault(spec.source, set()).add(spec.nhanes_code)
    wanted.setdefault(TARGET_SOURCE, set()).add(TARGET_CODE)
    return {source: sorted(codes) for source, codes in sorted(wanted.items())}


def rename_map(tier: Tier = "clinical") -> dict[str, str]:
    """NHANES code -> feature name."""
    return {
        spec.nhanes_code: spec.name
        for spec in FEATURES
        if spec.nhanes_code and _in_tier(spec.tier, tier)
    }


def add_engineered(frame: pd.DataFrame, tier: Tier) -> pd.DataFrame:
    """Add every derived and binned column the given tier expects.

    The fitted ColumnTransformer does **not** do this: it only imputes, scales
    and one-hots. Call this before transforming, at train and at inference time,
    so the two paths cannot diverge.
    """
    out = frame.copy()
    for spec in DERIVED:
        if not _in_tier(spec.tier, tier):
            continue
        if any(p not in out.columns for p in spec.parents):
            out[spec.name] = np.nan
        else:
            out[spec.name] = spec.fn(out)
    for spec in BINS:
        if not _in_tier(spec.tier, tier):
            continue
        # np.nan, not None: see coerce_dtypes for why None defeats the imputer.
        out[spec.name] = (
            spec.apply(out) if spec.source in out.columns else np.nan
        )
    return out


def coerce_dtypes(frame: pd.DataFrame, tier: Tier) -> pd.DataFrame:
    """Force the exact dtypes the fitted OneHotEncoder was trained against.

    ``OneHotEncoder`` compares value *and* type on object columns, so ``2`` and
    ``2.0`` are different categories. Getting this wrong does not raise: with
    ``handle_unknown="ignore"`` the column silently one-hots to all zeros.
    """
    out = frame.copy()
    for name in numeric_features(tier):
        if name in out.columns:
            out[name] = pd.to_numeric(out[name], errors="coerce")
    for spec in CATEGORICAL:
        if not _in_tier(spec.tier, tier) or spec.name not in out.columns:
            continue
        want_int = bool(spec.categories) and isinstance(spec.categories[0], int)
        caster: Callable[[Any], Any] = int if want_int else float
        # Missing MUST be np.nan, never None. SimpleImputer detects missing
        # values in an object column with ``x != x``, which is False for None,
        # so a None slips past the imputer and then one-hots to an all-zero
        # block - the model silently scores as if the question were never
        # asked. np.nan is imputed to the most frequent category as intended.
        out[spec.name] = out[spec.name].map(
            lambda v, _c=caster: np.nan if pd.isna(v) else _c(v)
        ).astype(object)
    for spec in BINS:
        if _in_tier(spec.tier, tier) and spec.name in out.columns:
            out[spec.name] = out[spec.name].astype(object)
    return out


def clean_missing_codes(frame: pd.DataFrame) -> pd.DataFrame:
    """Replace NHANES refused / do-not-know sentinels with NaN on coded columns."""
    out = frame.copy()
    coded = [
        spec.name for spec in CATEGORICAL
        if spec.categories and set(spec.categories) <= {YES, NO, 1.0, 2.0, 3.0}
    ]
    for name in coded:
        if name in out.columns:
            out.loc[out[name].isin(MISSING_CODES), name] = np.nan
    return out


__all__ = [
    "BINS",
    "BINS_BY_NAME",
    "BY_NAME",
    "CATEGORICAL",
    "DERIVED",
    "DERIVED_BY_NAME",
    "FEATURES",
    "MIN_AGE",
    "MISSING_CODES",
    "NO",
    "NUMERIC",
    "QUESTIONS",
    "QUESTIONS_BY_CODE",
    "QUESTIONS_BY_FEATURE",
    "TARGET_CODE",
    "TARGET_KEEP",
    "TARGET_NAME",
    "TARGET_POSITIVE",
    "TARGET_SOURCE",
    "YES",
    "BinSpec",
    "DerivedSpec",
    "FeatureSpec",
    "QuestionSpec",
    "add_engineered",
    "askable_features",
    "categorical_features",
    "clean_missing_codes",
    "clinical_features",
    "coerce_dtypes",
    "lifestyle_features",
    "numeric_features",
    "rename_map",
    "source_columns",
]
