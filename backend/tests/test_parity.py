"""The guard that makes the rest of the model serving trustworthy.

Every encoding rule in ``app/ml/features.py`` fails **silently**: the fitted
``OneHotEncoder`` uses ``handle_unknown="ignore"``, so a wrong dtype or an
unknown category becomes an all-zero block and the model returns a
plausible-looking probability computed from nothing at all. No exception, no
warning, just a wrong number on a health dashboard.

So this file asserts that the API's path through the model is byte-identical to
calling the pickle directly, and that the specific traps actually bite when
violated. If you change ``features.py``, these tests are what tell you whether
you broke it.
"""

from __future__ import annotations

import nhanes_mapping as nm
import numpy as np
import pandas as pd
import pytest
from app.ml import features as feat

FULL_PROFILE = {
    "age": 55, "gender": 1, "ethnicity": 3,
    "bmi": 31.0, "waist_cm": 105.0,
    "systolic_bp": 135, "diastolic_bp": 85,
    "poverty_ratio": 2.0,
    "calories": 2200, "sugar_g": 130, "fiber_g": 11,
    "has_hypertension": 1.0, "ever_smoked": 1.0, "vigorous_work": 2.0,
    "weight_perception": 1.0, "heart_failure": 2.0, "coronary_disease": 2.0,
    "family_diabetes": 1.0, "sleep_trouble": 1.0, "vigorous_recreation": 2.0,
    "hba1c": 6.0, "total_cholesterol": 205, "creatinine": 0.9, "uric_acid": 6.1,
}


@pytest.mark.parametrize("tier", ["lifestyle", "clinical"])
def test_api_matches_direct_pickle_call(registry, tier):
    """The API's probability must equal a direct predict_proba to 1e-12."""
    if not registry.available(tier):
        pytest.skip(f"{tier} model not available")

    package = registry.package(tier)
    frame = feat.build_frame(FULL_PROFILE, tier, package)
    direct = float(
        package["model"].predict_proba(
            package["preprocessor"].transform(frame)
        )[0, 1]
    )
    through_api = registry.predict_sync(tier, FULL_PROFILE, explain=False)

    assert through_api["probability"] == pytest.approx(direct, abs=1e-12)


@pytest.mark.parametrize("tier", ["lifestyle", "clinical"])
def test_frame_column_order_matches_fit(registry, tier):
    """scikit-learn raises when transform sees a different column order."""
    if not registry.available(tier):
        pytest.skip(f"{tier} model not available")
    package = registry.package(tier)
    frame = feat.build_frame(FULL_PROFILE, tier, package)
    assert list(frame.columns) == list(package["preprocessor"].feature_names_in_)


def _encode(package, frame: pd.DataFrame, column: str, value: object) -> np.ndarray:
    """Encode a frame with one column overridden, bypassing our validation.

    This simulates the mistake reaching the encoder, which is what happens if a
    caller builds the frame by hand instead of going through profile_to_row.
    """
    altered = frame.copy()
    altered[column] = pd.Series([value], dtype=object)
    return package["preprocessor"].transform(altered)


def test_boolean_false_is_not_no(registry):
    """The dangerous trap: NHANES codes No as ``2.0``, so ``False`` means nothing.

    ``False``/``0`` is not a category, so it one-hots to an all-zero block and
    the model scores the patient as though the question were never asked - with
    no exception and no warning.
    """
    package = registry.package("lifestyle")
    base = feat.build_frame(FULL_PROFILE, "lifestyle", package)

    correct_no = _encode(package, base, "family_diabetes", 2.0)
    wrong_no = _encode(package, base, "family_diabetes", False)
    assert not np.allclose(correct_no, wrong_no), (
        "False encoded the same as 2.0, which would be surprising; if the "
        "encoder ever gains 0.0 as a category this test must be revisited."
    )

    # And confirm it really is the all-zero block, not some other category.
    assert np.allclose(
        wrong_no, _encode(package, base, "family_diabetes", 99.0)
    ), "an unknown value should encode identically to any other unknown value"

    # A properly missing value (np.nan) is imputed instead, so it must differ.
    missing = _encode(package, base, "family_diabetes", np.nan)
    assert not np.allclose(wrong_no, missing), (
        "an unknown value should differ from a missing one: missing is "
        "imputed to the most frequent category, unknown is silently zeroed"
    )


def test_missing_categoricals_are_nan_not_none(registry):
    """Regression: ``None`` defeats ``SimpleImputer`` and silently zeroes out.

    sklearn detects missing values in an object column with ``x != x``, which is
    False for ``None``. A ``None`` therefore slips past the imputer and reaches
    ``OneHotEncoder`` as an unknown category, one-hotting to all zeros - so the
    model scores the patient as though the question had never been asked,
    instead of using the most frequent category.

    This bug was live in ``profile_to_row`` and ``coerce_dtypes``, and it
    affected every unanswered categorical for every patient. These assertions
    are what keep it from coming back.
    """
    package = registry.package("lifestyle")
    row = feat.profile_to_row({"age": 50}, "lifestyle")
    for name, value in row.items():
        assert value is not None, (
            f"{name} is None; missing values must be np.nan or the imputer is "
            "bypassed"
        )

    frame = feat.build_frame({"age": 50}, "lifestyle", package)
    assert not frame.isin([None]).any().any(), (
        "build_frame produced a None; use np.nan for missing"
    )

    # The end-to-end proof: the encoded block for an unanswered categorical
    # must be the imputed category, not all zeros.
    encoded = package["preprocessor"].transform(frame)[0]
    columns = list(package["preprocessor"].get_feature_names_out())
    block = [
        encoded[index] for index, name in enumerate(columns)
        if name.startswith("family_diabetes_")
    ]
    assert sum(block) == pytest.approx(1.0), (
        f"unanswered family_diabetes encoded to {block}; expected exactly one "
        "hot column from the imputer"
    )


def test_strings_do_not_match_numeric_categories(registry):
    """JSON often carries numbers as strings; they must be coerced first."""
    package = registry.package("lifestyle")
    base = feat.build_frame(FULL_PROFILE, "lifestyle", package)
    assert not np.allclose(
        _encode(package, base, "family_diabetes", 1.0),
        _encode(package, base, "family_diabetes", "1.0"),
    )


def test_int_and_float_are_interchangeable(registry):
    """Documents the opposite of what this repository used to claim.

    An earlier note said the encoder compares value *and* type, so ``2 != 2.0``.
    It does not: comparison is numeric. Pinning that down matters, because
    chasing a non-existent dtype bug wastes time that belongs on the real trap
    above.
    """
    package = registry.package("lifestyle")
    base = feat.build_frame(FULL_PROFILE, "lifestyle", package)
    reference = _encode(package, base, "family_diabetes", 1.0)
    for equivalent in (1, True, np.float64(1.0)):
        assert np.allclose(
            reference, _encode(package, base, "family_diabetes", equivalent)
        ), f"{equivalent!r} should encode identically to 1.0"


def test_unknown_category_is_rejected_not_ignored(registry):
    """An out-of-vocabulary category must raise here, not silently zero out."""
    with pytest.raises(feat.FeatureError):
        feat.profile_to_row({**FULL_PROFILE, "ethnicity": 5}, "clinical")


def test_dead_feature_is_pinned(registry):
    """``on_diabetes_med``'s encoder only ever saw 0.0."""
    row = feat.profile_to_row({**FULL_PROFILE, "on_diabetes_med": 1.0}, "clinical")
    assert row["on_diabetes_med"] == 0.0


def test_age_is_clamped_to_nhanes_topcode(registry):
    """NHANES top-codes age at 80; a 94-year-old must become 80, not 94."""
    row = feat.profile_to_row({**FULL_PROFILE, "age": 94}, "lifestyle")
    assert row["age"] == 80.0


def test_derived_features_are_computed_not_imputed(registry):
    """The ColumnTransformer does not build interactions; features.py must."""
    package = registry.package("clinical")
    frame = feat.build_frame(FULL_PROFILE, "clinical", package)

    assert frame["bmi_x_age"].iloc[0] == pytest.approx(31.0 * 55)
    assert frame["hba1c_x_waist"].iloc[0] == pytest.approx(6.0 * 105.0)
    # Note the x100 scaling, which is easy to drop.
    assert frame["sugar_per_cal"].iloc[0] == pytest.approx(130 / 2200 * 100)
    assert frame["waist_bmi_ratio"].iloc[0] == pytest.approx(105.0 / 31.0)


def test_binned_categories_use_right_closed_edges(registry):
    """``pd.cut(right=True)``: a BMI of exactly 25 is Normal, not Overweight."""
    package = registry.package("lifestyle")
    assert feat.build_frame(
        {**FULL_PROFILE, "bmi": 25.0}, "lifestyle", package
    )["bmi_category"].iloc[0] == "Normal"
    assert feat.build_frame(
        {**FULL_PROFILE, "bmi": 25.1}, "lifestyle", package
    )["bmi_category"].iloc[0] == "Overweight"


def test_empty_profile_scores_without_error(registry):
    """A brand-new patient has no values at all; the imputer must handle it."""
    result = registry.predict_sync("lifestyle", {}, explain=False)
    assert 0.0 <= result["probability"] <= 1.0
    assert len(result["missing_features"]) == len(
        nm.askable_features("lifestyle")
    )


def test_clinical_tier_requires_hba1c():
    """Without HbA1c the clinical score is mostly imputation, so it must not run."""
    assert feat.has_clinical_inputs({"bmi": 30}) is False
    assert feat.has_clinical_inputs({"bmi": 30, "hba1c": 6.1}) is True
