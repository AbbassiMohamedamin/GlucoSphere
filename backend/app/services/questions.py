"""The adaptive question engine.

Selection runs in Neo4j (see ``graph/repositories/questions.py``) because the
scoring is a traversal over what a patient has answered, weighted by each
question's information value. When the graph is unreachable the same ordering is
computed in Postgres instead: the bot degrades to a slightly less clever order
rather than stopping, which matters because answering questions is the main way
a patient's risk gets better.
"""

from __future__ import annotations

import logging
import random
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.graph.repositories import questions as graph_questions
from app.models import (
    AnswerType,
    PatientProfile,
    ProfileAnswer,
    QuestionBank,
    Tier,
)

logger = logging.getLogger(__name__)

#: Mirrors the Cypher: a stale answer is worth at most this much of a new one, so
#: an unanswered question of equal value always comes first.
STALE_WEIGHT = 0.7
JITTER_LOW, JITTER_SPAN = 0.85, 0.30


# --------------------------------------------------------------------------- #
# Which tiers to offer
# --------------------------------------------------------------------------- #


def tiers_for(profile: PatientProfile, db: Session) -> list[str]:
    """Clinical-tier lab questions are only offered once labs are in play.

    Asking a patient for their serum creatinine out of nowhere is a bad
    experience; once they have filed a medical report it is a reasonable
    follow-up.
    """
    from app.models import MedicalReport

    has_report = db.scalar(
        select(func.count(MedicalReport.id)).where(
            MedicalReport.profile_id == profile.id
        )
    )
    return ["lifestyle", "both", "clinical"] if has_report else ["lifestyle", "both"]


# --------------------------------------------------------------------------- #
# Latest answers
# --------------------------------------------------------------------------- #


def latest_answers(db: Session, profile_id: Any) -> dict[str, ProfileAnswer]:
    """Most recent answer per question code.

    Answers are append-only, so "current profile" is a window function over
    history rather than a mutable row.
    """
    rows = db.scalars(
        select(ProfileAnswer)
        .where(ProfileAnswer.profile_id == profile_id)
        .order_by(ProfileAnswer.question_code, ProfileAnswer.answered_at.desc())
    ).all()
    newest: dict[str, ProfileAnswer] = {}
    for row in rows:
        newest.setdefault(row.question_code, row)
    return newest


def feature_values(db: Session, profile_id: Any) -> dict[str, float]:
    """``{feature: value_norm}`` for the model, from the latest answers."""
    return {
        answer.feature: answer.value_norm
        for answer in latest_answers(db, profile_id).values()
        if answer.feature and answer.value_norm is not None
    }


def readable(question: QuestionBank, answer: ProfileAnswer) -> str:
    """Seeded answers store the model code ("1.0"); show the label instead."""
    raw = answer.value_raw or ""
    if raw in question.option_labels:
        return raw
    for option in question.options or []:
        if answer.value_norm is not None and option.get("value") == answer.value_norm:
            return str(option["label"])
    return raw.removesuffix(".0")


def profile_facts(db: Session, profile_id: Any) -> list[dict[str, Any]]:
    """Human-readable established facts for the bot's knowledge-base sidebar."""
    answers = latest_answers(db, profile_id)
    codes = list(answers)
    if not codes:
        return []
    bank = {
        question.code: question
        for question in db.scalars(
            select(QuestionBank).where(QuestionBank.code.in_(codes))
        ).all()
    }
    facts: list[dict[str, Any]] = []
    for code, answer in answers.items():
        question = bank.get(code)
        if question is None or answer.value_raw is None:
            continue
        facts.append({
            "code": code,
            "topic": question.topic,
            "question": question.text,
            "answer": readable(question, answer),
            "unit": question.unit,
            "answered_at": answer.answered_at,
            "stale": is_stale(answer.answered_at, question.ttl_days),
        })
    facts.sort(key=lambda row: row["topic"])
    return facts


# --------------------------------------------------------------------------- #
# Staleness and need
# --------------------------------------------------------------------------- #


def is_stale(answered_at: datetime | None, ttl_days: int | None) -> bool:
    if answered_at is None:
        return True
    if ttl_days is None:
        return False  # sex, family history: never re-asked
    if answered_at.tzinfo is None:
        answered_at = answered_at.replace(tzinfo=UTC)
    return datetime.now(UTC) - answered_at > timedelta(days=ttl_days)


def need_for(answered_at: datetime | None, ttl_days: int | None) -> float:
    """How much we want this answer: 1.0 unanswered, 0 fresh, in between stale."""
    if answered_at is None:
        return 1.0
    if ttl_days is None:
        return 0.0
    if answered_at.tzinfo is None:
        answered_at = answered_at.replace(tzinfo=UTC)
    age_days = (datetime.now(UTC) - answered_at).days
    if age_days <= ttl_days:
        return 0.0
    overdue = (age_days - ttl_days) / ttl_days
    return STALE_WEIGHT * min(1.0, overdue)


# --------------------------------------------------------------------------- #
# Selection
# --------------------------------------------------------------------------- #


def _serialise(question: QuestionBank, need: float, is_new: bool) -> dict[str, Any]:
    return {
        "code": question.code,
        "text": question.text,
        "topic": question.topic,
        "answer_type": question.answer_type.value,
        "options": question.option_labels,
        "unit": question.unit,
        "minimum": question.minimum,
        "maximum": question.maximum,
        "help_text": question.help_text,
        "information_value": question.information_value,
        "need": round(need, 4),
        "is_new": is_new,
    }


def _from_postgres(
    db: Session, profile: PatientProfile, tiers: list[str], limit: int
) -> list[dict[str, Any]]:
    """Fallback ordering, same formula as the Cypher."""
    bank = db.scalars(
        select(QuestionBank).where(
            QuestionBank.is_active.is_(True),
            QuestionBank.tier.in_([Tier(t) for t in tiers]),
        )
    ).all()
    answers = latest_answers(db, profile.id)

    scored: list[tuple[float, dict[str, Any]]] = []
    for question in bank:
        answer = answers.get(question.code)
        answered_at = answer.answered_at if answer else None
        need = need_for(answered_at, question.ttl_days)
        if need <= 0:
            continue
        jitter = JITTER_LOW + JITTER_SPAN * random.random()
        score = question.information_value * need * jitter
        scored.append((score, _serialise(question, need, answer is None)))

    scored.sort(key=lambda row: row[0], reverse=True)
    return [payload for _, payload in scored[:limit]]


def next_questions(
    db: Session, profile: PatientProfile, limit: int | None = None
) -> dict[str, Any]:
    """The next questions to ask, and where the ordering came from."""
    limit = limit or settings.question_batch_size
    tiers = tiers_for(profile, db)

    rows = graph_questions.next_questions(str(profile.id), tiers, limit)
    if rows:
        for row in rows:
            # The graph stores options as the label list already.
            row["options"] = row.get("options") or []
            row["need"] = round(float(row.get("need") or 0), 4)
            row.pop("score", None)
        return {"source": "graph", "questions": rows}

    return {
        "source": "postgres",
        "questions": _from_postgres(db, profile, tiers, limit),
    }


# --------------------------------------------------------------------------- #
# Completeness
# --------------------------------------------------------------------------- #


def completeness(db: Session, profile: PatientProfile) -> dict[str, Any]:
    """Derived, never stored.

    Reported two ways because the template shows both: a weighted percentage for
    the progress bar, and a plain count for the "4 of 5 questions" label.
    Weighting by information value is what makes answering a high-value question
    visibly move the bar - a raw count would treat family history and uric acid
    as equally important.
    """
    tiers = tiers_for(profile, db)

    row = graph_questions.completeness(str(profile.id), tiers)
    if not row or not row.get("total_value"):
        bank = db.scalars(
            select(QuestionBank).where(
                QuestionBank.is_active.is_(True),
                QuestionBank.tier.in_([Tier(t) for t in tiers]),
            )
        ).all()
        answers = latest_answers(db, profile.id)
        total_value = sum(q.information_value for q in bank) or 1.0
        answered_value = sum(
            q.information_value for q in bank
            if (a := answers.get(q.code)) is not None
            and not is_stale(a.answered_at, q.ttl_days)
        )
        total_count = len(bank)
        answered_count = sum(
            1 for q in bank
            if (a := answers.get(q.code)) is not None
            and not is_stale(a.answered_at, q.ttl_days)
        )
    else:
        total_value = float(row["total_value"]) or 1.0
        answered_value = float(row["answered_value"] or 0)
        total_count = int(row["total_count"] or 0)
        answered_count = int(row["answered_count"] or 0)

    return {
        "weighted": round(answered_value / total_value, 4),
        "answered_count": answered_count,
        "total_count": total_count,
        "label": f"{answered_count} of {total_count} questions",
    }


# --------------------------------------------------------------------------- #
# Recording an answer
# --------------------------------------------------------------------------- #


def record_answer(
    db: Session,
    profile: PatientProfile,
    question: QuestionBank,
    raw_value: Any,
    source: Any,
) -> ProfileAnswer:
    """Append an answer. Never updates - see ``ProfileAnswer``."""
    normalised = question.normalize(raw_value)
    answer = ProfileAnswer(
        profile_id=profile.id,
        question_code=question.code,
        feature=question.feature,
        value_raw=(
            ", ".join(map(str, raw_value)) if isinstance(raw_value, list)
            else str(raw_value) if raw_value is not None else None
        ),
        # bool is a subclass of int, so it has to be excluded explicitly or a
        # True/False would be stored as 1.0/0.0 and silently become a feature
        # value the encoder does not recognise.
        value_norm=(
            float(normalised)
            if isinstance(normalised, int | float) and not isinstance(normalised, bool)
            else None
        ),
        source=source,
    )
    db.add(answer)

    # Non-feature profiling answers are also denormalised onto the profile so
    # the UI can read them without replaying the answer history.
    if question.feature is None and isinstance(normalised, str):
        if question.code == "diabetes_type":
            profile.diabetes_type = normalised
        elif question.code == "monitoring":
            profile.monitoring = normalised
        elif question.code == "treatment":
            profile.treatment = normalised

    db.commit()
    db.refresh(answer)
    return answer


# --------------------------------------------------------------------------- #
# Seeding the bank from the mapping
# --------------------------------------------------------------------------- #


def sync_bank(db: Session, information_values: dict[str, float] | None = None) -> int:
    """Upsert the question bank from ``ml/nhanes_mapping.py``.

    Generated rather than hand-written, so a question can never disagree with
    the feature it fills or the range the model accepts.
    """
    import nhanes_mapping as nm

    values = information_values or {}
    count = 0
    for spec in nm.QUESTIONS:
        existing = db.scalar(select(QuestionBank).where(QuestionBank.code == spec.code))
        options = [
            {"label": label, "value": value} for label, value in spec.options
        ]
        information_value = values.get(
            spec.feature or "", spec.default_information_value
        )
        fields = {
            "text": spec.text,
            "topic": spec.topic,
            "answer_type": AnswerType(spec.answer_type),
            "tier": Tier(spec.tier),
            "options": options,
            "feature": spec.feature,
            "unit": spec.unit,
            "minimum": spec.minimum,
            "maximum": spec.maximum,
            "ttl_days": spec.ttl_days,
            "information_value": information_value,
            "information_value_source": "nhanes_mapping" if not values else "shap",
            "help_text": spec.help_text or None,
            "alert_on_publish": spec.alert_on_publish,
            "order_hint": spec.order_hint,
        }
        if existing is None:
            db.add(QuestionBank(code=spec.code, is_active=True, **fields))
        else:
            for key, value in fields.items():
                setattr(existing, key, value)
        count += 1
    db.commit()
    return count


def push_bank_to_graph(db: Session) -> None:
    """Project the bank into Neo4j, with its Feature nodes and FILLS edges."""
    import nhanes_mapping as nm

    bank = db.scalars(select(QuestionBank)).all()
    rows = [
        {
            "code": q.code,
            "text": q.text,
            "topic": q.topic,
            "answer_type": q.answer_type.value,
            "options": q.option_labels,
            "unit": q.unit,
            "minimum": q.minimum,
            "maximum": q.maximum,
            "ttl_days": q.ttl_days,
            "information_value": q.information_value,
            "help_text": q.help_text,
            "is_active": q.is_active,
            "alert_on_publish": q.alert_on_publish,
            "order_hint": q.order_hint,
            "tier": q.tier.value,
            "feature": q.feature,
            "feature_kind": (
                nm.BY_NAME[q.feature].kind if q.feature in nm.BY_NAME else "numeric"
            ),
        }
        for q in bank
    ]
    graph_questions.upsert_questions(rows)
