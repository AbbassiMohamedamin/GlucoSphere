"""Quiz rounds: answers stay on the server, explanations arrive after answering."""

from __future__ import annotations

import pytest
from app.db.session import SessionLocal
from app.models import QuizQuestion
from app.services import quiz_ai


@pytest.fixture
def bank():
    db = SessionLocal()
    rows = [
        QuizQuestion(prompt=f"Bank question {n}?", options=["A", "B", "C", "D"],
                     correct_index=n % 4, explanation=f"Because {n}.",
                     category="Nutrition", is_active=True)
        for n in range(8)
    ]
    db.add_all(rows)
    db.commit()
    yield
    for row in rows:
        db.delete(row)
    db.commit()
    db.close()


def _register(client, email):
    body = {"email": email, "password": "glucose123", "first_name": "T",
            "last_name": "User", "accepted_terms": True}
    client.post("/api/v1/auth/register", json=body)
    token = client.post("/api/v1/auth/login",
                        json={"email": email, "password": "glucose123"}).json()
    return {"Authorization": f"Bearer {token['access_token']}"}


def test_round_without_ai_uses_the_reviewed_bank(client, patient, bank):
    themes = client.get("/api/v1/quiz/themes", headers=patient["headers"]).json()
    assert themes["ai"] is False
    assert {t["key"] for t in themes["themes"]} >= {"surprise", "food", "myths"}

    response = client.post("/api/v1/quiz/round", headers=patient["headers"],
                           json={"theme": "food", "difficulty": "easy"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["engine"] == "bank"
    assert 1 <= len(body["questions"]) <= quiz_ai.ROUND_SIZE
    for q in body["questions"]:
        # The answer and explanations must not reach the browser early.
        assert "correct_index" not in q
        assert "explanation" not in q and "twist" not in q

    first = body["questions"][0]
    check = client.post("/api/v1/quiz/check", headers=patient["headers"],
                        json={"question_id": first["id"], "chosen_index": 0}).json()
    assert {"correct", "correct_index", "explanation", "source", "twist"} <= set(check)
    assert check["source"] == "bank"


def test_validator_rejects_bad_questions_and_shuffles():
    good = {"kind": "choice", "question": "Which food has the most fibre?",
            "options": ["Lentils", "White rice", "Cola", "Butter"], "correct_index": 0,
            "why": "Pulses are high in fibre.", "twist": "Beans count too.",
            "option_explanations": ["High fibre.", "Refined.", "No fibre.", "Fat."],
            "image": "not-a-real-key", "plot_twist": False}
    out = quiz_ai._validate(good, "food")
    assert out is not None
    # Whatever the shuffle did, the answer and its reason still line up.
    assert out["options"][out["correct_index"]] == "Lentils"
    assert out["option_explanations"][out["correct_index"]] == "High fibre."
    assert out["image_key"] == quiz_ai.THEME_IMAGE["food"]

    assert quiz_ai._validate({**good, "correct_index": 7}, "food") is None
    assert quiz_ai._validate({**good, "options": ["Same", "same"]}, "food") is None
    myth = quiz_ai._validate({**good, "kind": "myth", "correct_index": 1,
                              "option_explanations": ["x", "y"]}, "myths")
    assert myth["options"] == ["Myth", "Fact"] and myth["correct_index"] == 1


def test_generated_questions_belong_to_their_player(client, patient):
    db = SessionLocal()
    from app.models import User
    owner = db.query(User).filter(User.email == patient["email"]).one()
    row = QuizQuestion(prompt="Private?", options=["Myth", "Fact"], correct_index=0,
                       explanation="x", category="Myths", is_active=False,
                       source="ai", owner_id=owner.id)
    db.add(row)
    db.commit()
    row_id = str(row.id)
    db.close()

    mine = client.post("/api/v1/quiz/check", headers=patient["headers"],
                       json={"question_id": row_id, "chosen_index": 0})
    assert mine.status_code == 200

    other = _register(client, "someone.else@example.com")
    theirs = client.post("/api/v1/quiz/check", headers=other,
                         json={"question_id": row_id, "chosen_index": 0})
    assert theirs.status_code == 404


def test_quiz_images_are_whitelisted(client):
    assert client.get("/api/v1/quiz/images/..%2F..%2Fconfig.py").status_code == 404
    assert client.get("/api/v1/quiz/images/nope.jpg").status_code == 404
    keys = quiz_ai.image_keys()
    if keys:
        ok = client.get(f"/api/v1/quiz/images/{keys[0]}.jpg")
        assert ok.status_code == 200 and ok.headers["content-type"] == "image/jpeg"


def test_near_repeats_are_detected():
    old = ["Which strategy best slows the rise of blood glucose after a meal?"]
    assert quiz_ai._is_repeat(
        "Which practice most effectively slows the rise of blood glucose after a meal?", old)
    assert not quiz_ai._is_repeat("What does an HbA1c test show?", old)
    assert quiz_ai.MYTH_PREFIX.sub("", "Myth or Fact: Sugar causes diabetes.") == \
        "Sugar causes diabetes."
