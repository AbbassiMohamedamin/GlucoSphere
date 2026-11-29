"""The adaptive question engine's selection behaviour."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from app.services import questions as question_service


def _codes(client, patient, limit: int = 3) -> list[str]:
    response = client.get(
        f"/api/v1/questions/next?limit={limit}", headers=patient["headers"]
    )
    assert response.status_code == 200
    return [q["code"] for q in response.json()["questions"]]


def test_empty_profile_is_offered_high_value_questions(client, patient):
    """An empty profile should be asked about the things that matter most,
    not whatever happens to be first alphabetically."""
    response = client.get(
        "/api/v1/questions/next?limit=5", headers=patient["headers"]
    )
    questions = response.json()["questions"]
    assert questions

    values = [q["information_value"] for q in questions]
    assert max(values) >= 0.5, (
        f"nothing high-value was offered to an empty profile: {values}"
    )
    assert all(q["is_new"] for q in questions)
    assert all(q["need"] == pytest.approx(1.0) for q in questions)


def test_answered_questions_are_not_re_asked(client, patient):
    first = _codes(client, patient, limit=1)[0]
    question = next(
        q for q in client.get(
            "/api/v1/questions/next?limit=10", headers=patient["headers"]
        ).json()["questions"] if q["code"] == first
    )
    value = question["options"][0] if question["options"] else question["minimum"]

    client.post(f"/api/v1/questions/{first}/answer",
                headers=patient["headers"], json={"value": value})

    for _ in range(3):
        assert first not in _codes(client, patient, limit=5)


def test_lab_questions_are_withheld_until_a_report_exists(client, patient):
    """Asking someone for their serum creatinine unprompted is a bad
    experience; after a report it is a reasonable follow-up."""
    before = _codes(client, patient, limit=30)
    assert "creatinine" not in before
    assert "hba1c" not in before

    client.post("/api/v1/reports", headers=patient["headers"],
                json={"doctor": "Dr Test"})

    after = _codes(client, patient, limit=30)
    assert "hba1c" in after


def test_selection_varies_between_calls(client, patient):
    """The jitter should reshuffle near-ties so the bot does not feel robotic."""
    orderings = {tuple(_codes(client, patient, limit=6)) for _ in range(12)}
    assert len(orderings) > 1, "the question order never varied across 12 calls"


def test_jitter_never_promotes_a_low_value_question_to_first(client, patient):
    """+/-15% must only reshuffle near-ties, never invert the ranking."""
    firsts = {_codes(client, patient, limit=1)[0] for _ in range(15)}
    response = client.get(
        "/api/v1/questions/next?limit=30", headers=patient["headers"]
    ).json()["questions"]
    values = {q["code"]: q["information_value"] for q in response}
    best = max(values.values())
    for code in firsts:
        # 0.85 x best_value <= 1.15 x chosen_value must hold for any reachable
        # first choice.
        assert values[code] * 1.15 >= best * 0.85, (
            f"{code} ({values[code]}) was ranked first despite a {best} option"
        )


def test_need_is_one_for_unanswered_and_zero_for_fresh():
    now = datetime.now(UTC)
    assert question_service.need_for(None, 30) == 1.0
    assert question_service.need_for(now, 30) == 0.0
    # Immutable facts are never re-asked.
    assert question_service.need_for(now - timedelta(days=9999), None) == 0.0


def test_stale_need_is_capped_below_unanswered():
    """A stale answer must never outrank a never-answered question of equal
    value, or the bot re-asks yesterday's diet recall while family history is
    still blank."""
    very_stale = datetime.now(UTC) - timedelta(days=900)
    need = question_service.need_for(very_stale, 7)
    assert 0 < need <= question_service.STALE_WEIGHT < 1.0


def test_stale_answers_are_offered_again(client, patient, questions_seeded):
    """Diet recalls have a 7-day TTL, so an old one should return.

    The answer is backdated in Postgres **and** re-projected, because the graph
    is what ranks questions when it is reachable. Changing only the relational
    row would leave the two stores disagreeing about staleness, which is not a
    state the running system can reach: answers are projected as they are
    written.
    """
    from app.db.session import SessionLocal
    from app.models import PatientProfile, ProfileAnswer, User
    from app.services import graph_sync
    from sqlalchemy import select

    client.post("/api/v1/questions/sugar_g/answer",
                headers=patient["headers"], json={"value": 120})
    assert "sugar_g" not in _codes(client, patient, limit=30)

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == patient["email"]))
        profile = db.scalar(
            select(PatientProfile).where(PatientProfile.user_id == user.id)
        )
        answer = db.scalar(
            select(ProfileAnswer).where(
                ProfileAnswer.profile_id == profile.id,
                ProfileAnswer.question_code == "sugar_g",
            )
        )
        answer.answered_at = datetime.now(UTC) - timedelta(days=60)
        db.commit()
        graph_sync.project_patient(db, profile)

    assert "sugar_g" in _codes(client, patient, limit=30)


def test_is_stale_respects_ttl():
    now = datetime.now(UTC)
    assert question_service.is_stale(None, 30) is True
    assert question_service.is_stale(now, 30) is False
    assert question_service.is_stale(now - timedelta(days=31), 30) is True
    assert question_service.is_stale(now - timedelta(days=5000), None) is False
