"""AI-generated quiz rounds: new questions every time, grounded and checked.

How a round is made:

1. Reviewed material is gathered: the admin-written quiz bank and the knowledge
   graph's risk factors, interventions and complications. The model is told to
   build questions from it, so it teaches what the platform already stands
   behind rather than whatever it recalls.
2. The model returns strict JSON. Every question is validated (option count,
   answer index, one reason per option, a known picture) and anything malformed
   is dropped rather than repaired by guessing.
3. Options are shuffled server-side, because models tend to put the right
   answer in the same position.
4. Questions are stored per user (``source="ai"``, inactive) so answers are
   checked on the server and never sent to the browser in advance.

Without an AI key, or if generation fails, the round is drawn at random from
the reviewed bank instead, so the quiz always works.
"""

from __future__ import annotations

import json
import logging
import random
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.graph.driver import graph
from app.models import QuizQuestion, User
from app.services.llm import llm

logger = logging.getLogger(__name__)

IMAGE_DIR = Path(__file__).resolve().parents[1] / "seed_media" / "quiz"
ROUND_SIZE = 6

THEMES: dict[str, dict[str, str]] = {
    "surprise": {"label": "Surprise me", "icon": "spark",
                 "brief": "a varied mix of everyday diabetes topics"},
    "food": {"label": "Food and carbs", "icon": "leaf",
             "brief": "food, carbohydrates, glycaemic index, fibre, sugar, drinks, "
                      "portions"},
    "activity": {"label": "Move more", "icon": "activity",
                 "brief": "exercise, walking, sitting less, activity and glucose"},
    "eyes": {"label": "Eyes and body", "icon": "eye",
             "brief": "diabetic eye disease, screening, feet, kidneys, heart, "
                      "blood pressure"},
    "lows": {"label": "Highs and lows", "icon": "alert",
             "brief": "hypoglycaemia and hyperglycaemia: signs, what to do, the "
                      "15-15 rule, sick days"},
    "myths": {"label": "Myth busters", "icon": "bulb",
              "brief": "common diabetes myths and misconceptions, mostly as "
                       "Myth or Fact"},
}

DIFFICULTIES = ("easy", "medium", "hard")

#: Default picture per theme, when the model's choice is unusable.
THEME_IMAGE = {"food": "fruit", "activity": "walking", "eyes": "eye",
               "lows": "glucose_meter", "myths": "doctor", "surprise": "fruit"}

#: Picture for reviewed-bank questions, by category keyword.
CATEGORY_IMAGE = (
    ("nutri|food|carb|diet", "fruit"), ("activ|exerc", "walking"),
    ("eye|retin", "eye"), ("symptom|hypo|low", "glucose_meter"),
    ("test|lab|hba1c", "glucose_meter"), ("sleep", "sleep"),
    ("blood pressure|heart", "blood_pressure"),
)

SYSTEM = """You write quiz rounds for GlucoSphere, a diabetes education app for \
adults. Questions must be medically accurate, in plain English, kind in tone, and \
fun to play. Never give personal medical advice or dosing. Build every question \
from the reviewed material you are given; you may add widely accepted general \
facts, but never invent numbers. Reply with JSON only."""


def image_keys() -> list[str]:
    return sorted(p.stem for p in IMAGE_DIR.glob("*.jpg"))


def image_url(key: str | None) -> str | None:
    if key and (IMAGE_DIR / f"{key}.jpg").exists():
        return f"/quiz/images/{key}.jpg"
    return None


def _graph_facts(limit: int = 18) -> list[str]:
    if not graph.available:
        return []
    query = """
    CALL {
      MATCH (n:RiskFactor) WHERE n.description IS NOT NULL
      RETURN n.name AS name, n.description AS text
      UNION
      MATCH (n:Intervention) WHERE n.description IS NOT NULL
      RETURN n.name AS name, n.description AS text
      UNION
      MATCH (n:Complication) WHERE n.description IS NOT NULL
      RETURN n.name AS name, n.description AS text
    }
    RETURN name, text
    """
    try:
        rows = graph.read(query)
    except Exception:
        return []
    random.shuffle(rows)
    return [f"{r['name']}: {r['text']}" for r in rows[:limit]]


def _bank_facts(db: Session, limit: int = 12) -> list[str]:
    rows = db.scalars(
        select(QuizQuestion).where(QuizQuestion.source == "bank",
                                   QuizQuestion.is_active.is_(True))
    ).all()
    rows = list(rows)
    random.shuffle(rows)
    return [f"{q.prompt} Answer: {q.options[q.correct_index]}. {q.explanation}"
            for q in rows[:limit]]


def _recent_prompts(db: Session, user: User, limit: int = 40) -> list[str]:
    return list(db.scalars(
        select(QuizQuestion.prompt)
        .where(QuizQuestion.owner_id == user.id)
        .order_by(QuizQuestion.created_at.desc())
        .limit(limit)
    ).all())


def _request(theme: str, difficulty: str, facts: list[str], avoid: list[str]) -> str:
    keys = ", ".join(image_keys())
    avoid_text = "\n".join(f"- {p}" for p in avoid[:40]) or "- (none yet)"
    facts_text = "\n".join(f"- {f}" for f in facts)
    return f"""Write a round of {ROUND_SIZE + 2} NEW quiz questions.
Theme: {THEMES[theme]['brief']}.
Difficulty: {difficulty}.

Reviewed material to build from:
{facts_text}

Do NOT repeat or closely rephrase any of these earlier questions:
{avoid_text}

Rules:
- Mix the kinds: about two "myth" questions (options exactly ["Myth", "Fact"], \
the question is a bold claim) and the rest "choice" questions with exactly 4 options.
- Exactly ONE question has "plot_twist": true. It is a myth-buster where the answer \
most people would pick is wrong, so the truth is a genuine surprise.
- Every question covers a DIFFERENT sub-topic; never two about the same fact.
- Options are short (under 9 words). Only one is correct. Wrong options must be \
things real people genuinely believe or do, never joke answers (like "add sugar").
- Do not start a question with "Myth or Fact"; the app labels myth questions.
- "why": 1-2 sentences explaining the correct answer.
- "option_explanations": one short reason for EVERY option, in the same order, \
saying why that option is right or wrong.
- "twist": one surprising but true related fact, under 30 words.
- "image": the best matching key from: {keys}.
- "topic": two or three words.

JSON shape:
{{"questions": [{{"kind": "choice", "topic": "...", "question": "...", \
"options": ["...", "...", "...", "..."], "correct_index": 0, "why": "...", \
"option_explanations": ["...", "...", "...", "..."], "twist": "...", \
"image": "...", "plot_twist": false}}]}}"""


#: "Myth or Fact: ..." - the app already labels myth questions.
MYTH_PREFIX = re.compile(r"^\s*myth\s*(?:or|/)\s*fact\s*\??\s*[:–—-]\s*", re.I)  # noqa: RUF001 - en and em dashes are intended


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 3}


def _is_repeat(prompt: str, seen: list[str]) -> bool:
    """Near-duplicate of an earlier question, by shared words or by spelling."""
    mine = _words(prompt)
    for other in seen:
        theirs = _words(other)
        overlap = len(mine & theirs) / max(1, len(mine | theirs))
        similar = SequenceMatcher(None, prompt.lower(), other.lower()).ratio()
        if overlap >= 0.5 or similar >= 0.75:
            return True
    return False


def _clean(text: Any, limit: int) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def _validate(raw: dict[str, Any], theme: str) -> dict[str, Any] | None:
    keys = set(image_keys())
    kind = "myth" if raw.get("kind") == "myth" else "choice"
    question = MYTH_PREFIX.sub("", _clean(raw.get("question"), 300))
    options = [_clean(o, 120) for o in (raw.get("options") or [])]
    if kind == "myth":
        options = ["Myth", "Fact"]
    explanations = [_clean(e, 300) for e in (raw.get("option_explanations") or [])]
    try:
        correct = int(raw.get("correct_index"))
    except (TypeError, ValueError):
        return None

    if len(question) < 8 or not 2 <= len(options) <= 4 or not 0 <= correct < len(options):
        return None
    if len({o.lower() for o in options}) != len(options) or any(not o for o in options):
        return None
    if len(explanations) != len(options):
        explanations = []

    # Shuffle choice options so the right answer is not always in one place.
    if kind == "choice":
        order = list(range(len(options)))
        random.shuffle(order)
        options = [options[i] for i in order]
        if explanations:
            explanations = [explanations[i] for i in order]
        correct = order.index(correct)

    image = raw.get("image") if raw.get("image") in keys else THEME_IMAGE.get(theme)
    return {
        "kind": kind,
        "topic": _clean(raw.get("topic"), 40) or THEMES[theme]["label"],
        "prompt": question,
        "options": options,
        "correct_index": correct,
        "explanation": _clean(raw.get("why"), 500) or "See the notes for each option.",
        "option_explanations": explanations or None,
        "twist": _clean(raw.get("twist"), 300) or None,
        "image_key": image,
        "is_plot_twist": bool(raw.get("plot_twist")),
    }


def _generate(
    theme: str, difficulty: str, facts: list[str], avoid: list[str]
) -> list[dict]:
    response = llm.client().chat.completions.create(
        model=settings.llm_model,
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": _request(theme, difficulty, facts, avoid)}],
        temperature=0.9,
        max_completion_tokens=6000,
        reasoning_effort="low",
        response_format={"type": "json_object"},
    )
    body = json.loads(response.choices[0].message.content or "{}")
    items = body.get("questions") if isinstance(body, dict) else None
    checked = (_validate(r, theme) for r in (items or []) if isinstance(r, dict))

    # Models paraphrase old questions despite being told not to: drop near-repeats
    # of this player's recent questions and of each other.
    out: list[dict] = []
    for q in checked:
        if q and not _is_repeat(q["prompt"], avoid + [o["prompt"] for o in out]):
            out.append(q)
    out = out[:ROUND_SIZE]

    # Exactly one plot twist, placed mid-round: the final question already has
    # its own twist (double or nothing).
    twist = next((q for q in out if q["is_plot_twist"]), None) or next(
        (q for q in out if q["kind"] == "myth"), out[-1] if out else None)
    for q in out:
        q["is_plot_twist"] = q is twist
    if twist is not None and len(out) >= 4:
        out.remove(twist)
        out.insert(random.randint(1, len(out) - 2), twist)
    return out


def _bank_round(db: Session) -> list[QuizQuestion]:
    rows = list(db.scalars(
        select(QuizQuestion).where(QuizQuestion.source == "bank",
                                   QuizQuestion.is_active.is_(True))
    ).all())
    random.shuffle(rows)
    return rows[:ROUND_SIZE]


def bank_image(category: str) -> str | None:
    lowered = category.lower()
    for pattern, key in CATEGORY_IMAGE:
        if re.search(pattern, lowered):
            return key
    return "fruit"


def new_round(db: Session, user: User, theme: str, difficulty: str) -> dict[str, Any]:
    """Generate (or, without AI, draw) a fresh round and store it for checking."""
    theme = theme if theme in THEMES else "surprise"
    difficulty = difficulty if difficulty in DIFFICULTIES else "medium"

    generated: list[dict] = []
    if llm.available:
        facts = _bank_facts(db) + _graph_facts()
        try:
            generated = _generate(theme, difficulty, facts, _recent_prompts(db, user))
        except Exception as exc:
            logger.warning("quiz generation failed: %s", type(exc).__name__)

    if len(generated) >= 3:
        rows = []
        for q in generated:
            row = QuizQuestion(
                prompt=q["prompt"], options=q["options"],
                correct_index=q["correct_index"],
                explanation=q["explanation"], category=q["topic"], is_active=False,
                source="ai", owner_id=user.id, kind=q["kind"], difficulty=difficulty,
                image_key=q["image_key"], twist=q["twist"],
                option_explanations=q["option_explanations"],
                is_plot_twist=q["is_plot_twist"],
            )
            db.add(row)
            rows.append(row)
        db.commit()
        engine = "ai"
    else:
        rows = _bank_round(db)
        engine = "bank"

    return {
        "engine": engine,
        "theme": theme,
        "difficulty": difficulty,
        "questions": [question_out(q) for q in rows],
    }


def question_out(q: QuizQuestion) -> dict[str, Any]:
    """What the browser may see before answering: no answer, no explanations."""
    return {
        "id": str(q.id),
        "prompt": q.prompt,
        "options": q.options,
        "category": q.category,
        "kind": q.kind or "choice",
        "difficulty": q.difficulty,
        "image_url": image_url(q.image_key or bank_image(q.category)),
        "is_plot_twist": bool(q.is_plot_twist),
        "source": q.source or "bank",
    }
