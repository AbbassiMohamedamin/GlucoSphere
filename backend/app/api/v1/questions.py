"""The profile bot: which question to ask next, and what an answer changes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.deps import DbSession, OwnProfile
from app.models import AnswerSource, QuestionBank
from app.schemas import (
    AnswerRequest,
    AnswerResponse,
    CompletenessOut,
    FactOut,
    NextQuestionsOut,
    QuestionOut,
)
from app.services import questions as question_service
from app.services import risk as risk_service

router = APIRouter(prefix="/questions", tags=["questions"])


@router.get("/next", response_model=NextQuestionsOut)
def next_questions(
    db: DbSession, profile: OwnProfile, limit: int | None = None
) -> dict:
    """The highest-value questions this patient has not answered (or that went
    stale), ordered by information value with a small random tie-break.

    ``source`` says whether the graph or the Postgres fallback produced the
    ordering, so a degraded engine is visible rather than silent.
    """
    return question_service.next_questions(db, profile, limit)


@router.get("/completeness", response_model=CompletenessOut)
def completeness(db: DbSession, profile: OwnProfile) -> dict:
    return question_service.completeness(db, profile)


@router.get("/facts", response_model=list[FactOut])
def facts(db: DbSession, profile: OwnProfile) -> list[dict]:
    """Established facts for the bot's knowledge-base sidebar."""
    return question_service.profile_facts(db, profile.id)


@router.get("/{code}", response_model=QuestionOut)
def get_question(code: str, db: DbSession, _: OwnProfile) -> dict:
    """One question, so a saved answer can be changed."""
    question = db.scalar(
        select(QuestionBank).where(
            QuestionBank.code == code, QuestionBank.is_active.is_(True)
        )
    )
    if question is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown question")
    return question_service._serialise(question, 0.0, False)


@router.post("/{code}/answer", response_model=AnswerResponse)
def answer(
    code: str,
    payload: AnswerRequest,
    db: DbSession,
    profile: OwnProfile,
) -> dict:
    """Record an answer, rescore, and return the new assessment.

    The answer is appended (never updated), so the dashboard trend gains a point
    and the history stays intact.
    """
    question = db.scalar(
        select(QuestionBank).where(
            QuestionBank.code == code, QuestionBank.is_active.is_(True)
        )
    )
    if question is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown question")

    try:
        record = question_service.record_answer(
            db, profile, question, payload.value, AnswerSource.bot
        )
    except ValueError as exc:
        # Validation lives on the question definition, so an out-of-range or
        # unknown option is a 422 rather than a silently ignored value.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    assessment = risk_service.on_answer(db, profile, record, question)
    following = question_service.next_questions(db, profile)

    return {
        "answer_id": record.id,
        "assessment": assessment,
        "next_questions": following["questions"],
    }
