"""Streaming chat for the health assistant and the platform guide."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Iterator
from datetime import datetime
from typing import Literal

import groq
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.config import settings
from app.db.base import utcnow
from app.deps import CurrentUser, DbSession, OwnProfile
from app.graph.repositories import personalization
from app.ml.dr_model import CLASS_LABELS
from app.models import Assessment, AssistantConversation, DRScan, Tier
from app.services import assistant as graph_assistant
from app.services import guardrails
from app.services import questions as question_service
from app.services.llm import Busy, build_context, guide_fallback, llm

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)
    mode: Literal["health", "guide"] = "health"
    #: Off unless the patient opts in: their answers would go to Groq.
    use_profile: bool = False
    scan_id: uuid.UUID | None = None
    page: str | None = Field(default=None, max_length=60)


class SavedMessage(ChatMessage):
    content: str = Field(min_length=1, max_length=16000)


class ConversationInput(BaseModel):
    messages: list[SavedMessage] = Field(min_length=1, max_length=500)


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    updated_at: datetime


class ConversationDetail(ConversationSummary):
    messages: list[SavedMessage]


def _owned_conversation(conversation_id: uuid.UUID, db: DbSession, user: CurrentUser) -> AssistantConversation:
    conversation = db.scalar(select(AssistantConversation).where(
        AssistantConversation.id == conversation_id, AssistantConversation.owner_id == user.id,
    ))
    if conversation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return conversation


@router.get("/history", response_model=list[ConversationSummary])
def list_history(db: DbSession, user: CurrentUser):
    return db.scalars(select(AssistantConversation)
                      .where(AssistantConversation.owner_id == user.id)
                      .order_by(AssistantConversation.updated_at.desc(), AssistantConversation.id)
                      .limit(100)).all()


@router.get("/history/{conversation_id}", response_model=ConversationDetail)
def get_history(conversation_id: uuid.UUID, db: DbSession, user: CurrentUser):
    return _owned_conversation(conversation_id, db, user)


@router.post("/history", response_model=ConversationDetail, status_code=status.HTTP_201_CREATED)
def create_history(payload: ConversationInput, db: DbSession, user: CurrentUser):
    conversation = AssistantConversation(owner_id=user.id)
    db.add(conversation)
    return _save_history(conversation, payload, db)


@router.put("/history/{conversation_id}", response_model=ConversationDetail)
def update_history(conversation_id: uuid.UUID, payload: ConversationInput, db: DbSession, user: CurrentUser):
    return _save_history(_owned_conversation(conversation_id, db, user), payload, db)


def _save_history(conversation: AssistantConversation, payload: ConversationInput, db: DbSession):
    first = next((message.content for message in payload.messages if message.role == "user"), "")
    conversation.title = " ".join(first.split())[:100] or "Assistant conversation"
    conversation.messages = [message.model_dump() for message in payload.messages]
    conversation.updated_at = utcnow()
    db.commit()
    return conversation


@router.delete("/history/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_history(conversation_id: uuid.UUID, db: DbSession, user: CurrentUser) -> None:
    db.delete(_owned_conversation(conversation_id, db, user))
    db.commit()


@router.get("/status")
def chat_status(_: CurrentUser) -> dict:
    return {"llm": llm.available}


def _turns(messages: list[ChatMessage]) -> list[dict[str, str]]:
    """The last turns, starting and ending on a user message."""
    turns = [m.model_dump() for m in messages[-20:]]
    while turns and turns[0]["role"] != "user":
        turns.pop(0)
    return turns


def _summary(
    db: DbSession, profile: OwnProfile, scan: DRScan | None, use_profile: bool
) -> dict | None:
    out: dict = {}
    if use_profile:
        latest = db.scalar(
            select(Assessment)
            .where(Assessment.profile_id == profile.id,
                   Assessment.tier == Tier.lifestyle)
            .order_by(Assessment.created_at.desc()).limit(1)
        )
        if latest:
            out["everyday_risk_score"] = {
                "probability": round(latest.probability, 2), "band": latest.band.value,
                "main_drivers": [
                    f"{d['feature']} {d['direction']} the score"
                    for d in (latest.drivers or [])[:5]
                ],
            }
        out["answers"] = {
            f"{f['topic']} / {f['code']}": f"{f['answer']} {f['unit'] or ''}".strip()
            for f in question_service.profile_facts(db, profile.id)
        }
        out["risk_factors"] = [
            f["name"] for f in personalization.factors(str(profile.id))
        ]
    if scan:
        out["eye_image_check"] = {
            "grade": CLASS_LABELS[scan.predicted_class.value],
            "grade_0_to_4": scan.severity,
            "model_confidence": round(scan.confidence, 2),
        }
    return out or None


def _event(**payload: object) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("")
def chat(
    payload: ChatRequest, db: DbSession, user: CurrentUser, profile: OwnProfile
) -> StreamingResponse:
    turns = _turns(payload.messages)
    if not turns or turns[-1]["role"] != "user":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "The last message must come from you")
    question = turns[-1]["content"]

    # Everything that needs the database happens before streaming starts.
    scan = db.get(DRScan, payload.scan_id) if payload.scan_id else None
    if scan is not None and scan.profile_id != profile.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan not found")

    reviewed: dict = {"text": "", "sources": [], "intent": "unknown"}
    context = ""
    if payload.mode == "health":
        reviewed = graph_assistant.answer(db, profile, question)
        known = reviewed["text"] if reviewed["intent"] not in ("unknown", "risk") else ""
        context = build_context(
            known, _summary(db, profile, scan, payload.use_profile))
    elif payload.page:
        context = f"The person is currently on the page: {payload.page}"

    use_llm = llm.available
    if use_llm:
        try:
            llm.check_rate(str(user.id))
        except Busy as exc:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "You are sending messages very quickly. Please wait a few minutes.",
            ) from exc

    def fallback() -> str:
        return guide_fallback(question) if payload.mode == "guide" else reviewed["text"]

    def blocked(text: str, stage: str, label: str) -> Iterator[str]:
        logger.info("Chat guard blocked a message: %s/%s", stage, label)
        yield _event(type="text", text=text)
        yield _event(type="done", engine="guard", sources=[],
                     guard={"stage": stage, "label": label})

    def events() -> Iterator[str]:
        # Guard 1: is the question in scope? Rules first, then the classifier.
        verdict = guardrails.check_input(
            turns, payload.mode, llm.client() if use_llm else None)
        if not verdict.allowed:
            yield from blocked(verdict.reply, "input", verdict.label)
            return

        engine, sent = "reviewed", False
        if use_llm:
            # Guard 2: each sentence is checked before it is sent.
            guard = guardrails.OutputGuard()
            source = llm.stream(payload.mode, turns, context)
            try:
                for text in guard.feed(source):
                    sent, engine = True, "ai"
                    yield _event(type="text", text=text)
                if guard.violation is None:
                    tail = guard.flush()
                    if tail:
                        sent, engine = True, "ai"
                        yield _event(type="text", text=tail)
            except groq.AuthenticationError:
                logger.error("Groq rejected the API key")
            except groq.APIError as exc:
                logger.warning("Groq call failed: %s", type(exc).__name__)
            finally:
                source.close()
            if guard.violation is None and sent and settings.guard_review_output:
                guard.violation = guardrails.judge_output(
                    llm.client(), question, guard.released)
            if guard.violation:
                logger.info("Chat guard replaced a reply: %s", guard.violation)
                yield _event(type="replace", text=guard.replacement)
                yield _event(type="done", engine="guard", sources=[],
                             guard={"stage": "output", "label": guard.violation})
                return
            if sent:
                yield _event(type="done", engine=engine, sources=[])
                return
        yield _event(type="text", text=fallback())
        yield _event(type="done", engine="reviewed", sources=reviewed["sources"][:6],
                     degraded=use_llm)

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
