"""The behaviour this whole project exists to produce.

The shipped clinical model cannot drive a tracked risk score: HbA1c and its
one-hot categories carry roughly 45% of its importance, so without labs the
imputer pins half the signal to "healthy" and every user collapses to the base
rate. These tests assert the fix actually works - that answering questions moves
the number and extends the trend, and that the clinical tier stays locked until
real lab values arrive.
"""

from __future__ import annotations

import pytest


def _answer(client, patient, code, value):
    return client.post(
        f"/api/v1/questions/{code}/answer",
        headers=patient["headers"],
        json={"value": value},
    )


def test_risk_moves_as_questions_are_answered(client, patient):
    """The specific failure this plan existed to prevent: a flat trend."""
    probabilities: list[float] = []

    start = client.get("/api/v1/assessments/current", headers=patient["headers"])
    assert start.status_code == 200
    probabilities.append(start.json()["lifestyle"]["probability"])

    for code, value in [
        ("age", 58),
        ("bmi", 34.0),
        ("family_diabetes", "Yes"),
        ("has_hypertension", "Yes"),
        ("waist_cm", 112.0),
    ]:
        response = _answer(client, patient, code, value)
        assert response.status_code == 200, response.text
        probabilities.append(
            response.json()["assessment"]["lifestyle"]["probability"]
        )

    assert len(set(probabilities)) > 1, (
        f"the lifestyle score never changed across five answers: {probabilities}"
    )
    # Those five answers all point the same way, so the score should end higher
    # than it began rather than merely wobbling.
    assert probabilities[-1] > probabilities[0]


def test_timeline_gains_a_point_per_answer(client, patient):
    before = len(client.get(
        "/api/v1/assessments/timeline", headers=patient["headers"]
    ).json())

    _answer(client, patient, "age", 44)
    _answer(client, patient, "bmi", 27.5)

    after = client.get(
        "/api/v1/assessments/timeline", headers=patient["headers"]
    ).json()
    assert len(after) == before + 2
    assert all(0.0 <= point["probability"] <= 1.0 for point in after)


def test_clinical_tier_unlocks_only_with_labs(client, patient):
    current = client.get(
        "/api/v1/assessments/current", headers=patient["headers"]
    ).json()
    assert current["clinical_locked"] is True
    assert current["clinical"] is None

    response = client.post("/api/v1/reports", headers=patient["headers"], json={
        "doctor": "Dr Test", "hba1c": 6.2, "blood_pressure": "134/84",
    })
    assert response.status_code == 201, response.text

    after = client.get(
        "/api/v1/assessments/current", headers=patient["headers"]
    ).json()
    assert after["clinical_locked"] is False
    assert after["clinical"] is not None
    assert 0.0 <= after["clinical"]["probability"] <= 1.0


def test_completeness_is_weighted_not_merely_counted(client, patient):
    """Answering a high-value question must move the bar more than a low-value
    one, which a raw count could not express."""
    _answer(client, patient, "coronary_disease", "No")
    low = client.get(
        "/api/v1/questions/completeness", headers=patient["headers"]
    ).json()

    _answer(client, patient, "family_diabetes", "Yes")
    high = client.get(
        "/api/v1/questions/completeness", headers=patient["headers"]
    ).json()

    assert high["answered_count"] == low["answered_count"] + 1
    low_gain = low["weighted"]
    high_gain = high["weighted"] - low["weighted"]
    assert high_gain > 0
    # family_diabetes carries far more information value than coronary_disease.
    assert high_gain > low_gain / max(low["answered_count"], 1)


def test_missing_features_shrink_as_profile_fills(client, patient):
    first = client.get(
        "/api/v1/assessments/current", headers=patient["headers"]
    ).json()["lifestyle"]["missing_features"]

    _answer(client, patient, "bmi", 30.0)

    second = client.get(
        "/api/v1/assessments/current", headers=patient["headers"]
    ).json()["lifestyle"]["missing_features"]

    assert "bmi" in first
    assert "bmi" not in second
    assert len(second) == len(first) - 1


def test_answer_history_is_appended_never_overwritten(client, patient):
    """History is the product: the trend only means something if old answers
    survive."""
    _answer(client, patient, "bmi", 28.0)
    _answer(client, patient, "bmi", 33.0)

    facts = client.get("/api/v1/questions/facts",
                       headers=patient["headers"]).json()
    bmi = [f for f in facts if f["code"] == "bmi"]
    # The *current* view shows the latest value only...
    assert len(bmi) == 1
    assert bmi[0]["answer"] == "33"

    # ...but both answers produced their own assessment point.
    timeline = client.get(
        "/api/v1/assessments/timeline", headers=patient["headers"]
    ).json()
    triggers = [point["trigger"] for point in timeline]
    assert triggers.count("answer:bmi") == 2


@pytest.mark.parametrize("code,value", [
    ("bmi", 900),               # above the model's observed maximum
    ("family_diabetes", "Maybe"),  # not one of the defined options
])
def test_invalid_answers_are_rejected(client, patient, code, value):
    """Rejected loudly, because handle_unknown='ignore' would accept them
    silently and quietly corrupt the score."""
    response = _answer(client, patient, code, value)
    assert response.status_code == 422


def test_unknown_question_is_404(client, patient):
    assert _answer(client, patient, "not_a_real_question", 1).status_code == 404
