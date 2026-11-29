"""The explainable-AI endpoints: honest about what they claim, and read-only."""

from __future__ import annotations


def _answer(client, patient, code, value):
    response = client.post(
        f"/api/v1/questions/{code}/answer",
        headers=patient["headers"],
        json={"value": value},
    )
    assert response.status_code == 200, response.text


def _profile(client, patient):
    for code, value in [("age", 58), ("bmi", 33.0), ("waist_cm", 110.0),
                        ("systolic_bp", 150), ("family_diabetes", "Yes"),
                        ("vigorous_recreation", "No")]:
        _answer(client, patient, code, value)


def test_explanation_shape_and_consistency(client, patient):
    _profile(client, patient)
    current = client.get("/api/v1/assessments/current", headers=patient["headers"])
    body = client.get("/api/v1/assessments/explain", headers=patient["headers"])
    assert body.status_code == 200, body.text
    data = body.json()

    # Same model, same answers: the explained score is the live score.
    assert abs(data["probability"] - current.json()["lifestyle"]["probability"]) < 1e-9
    assert data["drivers"], "no drivers"
    assert max(d["strength"] for d in data["drivers"]) == 1.0
    assert data["model"]["limits"]

    # Every suggestion must actually lower the score, by the amount it claims.
    for s in data["suggestions"]:
        assert s["change"] < 0
        assert abs(s["after"] - (data["probability"] + s["change"])) < 1e-9

    # Unchangeable inputs are never offered as levers.
    levers = {lever["feature"] for lever in data["simulator"]}
    assert not levers & {"age", "gender", "ethnicity", "family_diabetes"}


def test_what_if_changes_nothing_stored(client, patient):
    _profile(client, patient)
    before = client.get("/api/v1/assessments/timeline", headers=patient["headers"]).json()

    response = client.post(
        "/api/v1/assessments/what-if", headers=patient["headers"],
        json={"overrides": {"waist_cm": 85, "vigorous_recreation": 1}},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["after"] != result["before"]
    assert abs(result["change"] - (result["after"] - result["before"])) < 1e-12

    after = client.get("/api/v1/assessments/timeline", headers=patient["headers"]).json()
    assert len(after) == len(before), "a what-if must not add a timeline point"


def test_what_if_rejects_unchangeable_inputs(client, patient):
    response = client.post(
        "/api/v1/assessments/what-if", headers=patient["headers"],
        json={"overrides": {"age": 25}},
    )
    assert response.status_code == 422
