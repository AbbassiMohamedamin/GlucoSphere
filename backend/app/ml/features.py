"""Build model-ready feature frames from a patient profile.

Every rule in here exists because getting it wrong does **not** raise. The
fitted ``OneHotEncoder`` uses ``handle_unknown="ignore"``, so a wrong value or
wrong dtype silently becomes an all-zero block and the model returns a
plausible-looking number computed from nothing. ``tests/test_parity.py`` is the
guard; treat it as part of this module.

The rules, each verified against the fitted encoders rather than assumed:

* **Yes/No is ``1.0`` = Yes and ``2.0`` = No, by value.** These are NHANES
  codes, not booleans. ``0`` and ``False`` are not "No" - they are not
  categories at all, so they one-hot to an all-zero block and the model scores
  the patient as if the question had never been asked.
* **Numbers and strings are different categories.** ``"1.0"`` does not match
  ``1.0``. Anything arriving from JSON as a string must be coerced first.
* **int vs float does *not* matter.** The encoder compares numerically, so
  ``1``, ``1.0``, ``True`` and ``np.float64(1.0)`` all match the category
  ``1.0``. (An earlier note in this repository claimed ``2 != 2.0`` for object
  columns; ``tests/test_parity.py`` shows that is false. The dangerous mistake
  is the wrong *value*, not the wrong type.)
* Derived features and binned categoricals are computed here, not by the
  ColumnTransformer, which only imputes/scales/encodes.
* The frame is reindexed to ``preprocessor.feature_names_in_``; scikit-learn
  raises if the column order differs from fit time.
* ``on_diabetes_med`` is pinned to ``0.0`` - the only value its encoder ever saw.
"""

from __future__ import annotations

from typing import Any

import nhanes_mapping as nm
import numpy as np
import pandas as pd


class FeatureError(ValueError):
    """A profile value is outside what the fitted model accepts."""


def _clamp(name: str, value: float) -> float:
    spec = nm.BY_NAME.get(name)
    if spec is None:
        return value
    if spec.minimum is not None and value < spec.minimum:
        return float(spec.minimum)
    if spec.maximum is not None and value > spec.maximum:
        return float(spec.maximum)
    return value


def profile_to_row(values: dict[str, Any], tier: nm.Tier) -> dict[str, Any]:
    """Normalise a ``{feature: value}`` mapping into one raw model row.

    Unknown keys are dropped, out-of-range numerics are clamped to the observed
    NHANES range (``age`` is top-coded at 80, so a 94-year-old becomes 80), and
    missing features stay missing so the fitted imputer handles them.
    """
    row: dict[str, Any] = {}

    for spec in nm.NUMERIC:
        if spec.tier not in ("both", tier):
            continue
        raw = values.get(spec.name)
        row[spec.name] = np.nan if raw is None else _clamp(spec.name, float(raw))

    for spec in nm.CATEGORICAL:
        if spec.tier not in ("both", tier):
            continue
        if spec.name == "on_diabetes_med":
            row[spec.name] = 0.0  # dead feature; see module docstring
            continue
        raw = values.get(spec.name)
        if raw is None:
            # np.nan, never None: None defeats SimpleImputer on object columns
            # and the value then one-hots to all zeros instead of being
            # imputed. See the module docstring.
            row[spec.name] = np.nan
            continue
        want_int = bool(spec.categories) and isinstance(spec.categories[0], int)
        coerced: Any = int(raw) if want_int else float(raw)
        if spec.categories and coerced not in spec.categories:
            raise FeatureError(
                f"{spec.name}={raw!r} is not one of {list(spec.categories)}. "
                "An unknown category would silently encode to all zeros."
            )
        row[spec.name] = coerced

    return row


def build_frame(
    values: dict[str, Any], tier: nm.Tier, package: dict[str, Any]
) -> pd.DataFrame:
    """Return a single-row frame in exactly the shape the package expects."""
    frame = pd.DataFrame([profile_to_row(values, tier)])
    frame = nm.add_engineered(frame, tier)
    frame = nm.coerce_dtypes(frame, tier)

    caps = package.get("outlier_caps") or {}
    for column, (low, high) in caps.items():
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce").clip(low, high)

    expected = list(package["preprocessor"].feature_names_in_)
    for name in expected:
        if name not in frame.columns:
            frame[name] = np.nan  # np.nan, not None - see the module docstring
    # Order matters: scikit-learn raises when transform sees a different order.
    return frame.reindex(columns=expected)


def missing_askable(values: dict[str, Any], tier: nm.Tier) -> list[str]:
    """Askable features with no value yet.

    Surfaced on every assessment so the UI can say how much of the score rests
    on imputation rather than on what the patient actually told us.
    """
    return [
        name for name in nm.askable_features(tier)
        if values.get(name) is None
    ]


def has_clinical_inputs(values: dict[str, Any]) -> bool:
    """Whether the clinical tier can run at all.

    HbA1c alone decides it: it and its one-hot categories carry roughly 45% of
    that model's importance, so without it the score is mostly imputation and we
    would rather report nothing than something meaningless.
    """
    return values.get("hba1c") is not None
