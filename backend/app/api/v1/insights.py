"""Graph-powered personalisation: cohorts, recommendations, factors, assistant."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.deps import DbSession, OwnProfile
from app.graph.repositories import personalization
from app.schemas import (
    AssistantRequest,
    AssistantResponse,
    CohortOut,
    RecommendationOut,
)
from app.services import assistant as assistant_service

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("/cohort", response_model=CohortOut)
def cohort(profile: OwnProfile) -> dict:
    """How this patient compares with similar profiles.

    Aggregates only, and withheld entirely below a minimum cohort size so a
    comparison cannot identify an individual peer.
    """
    return personalization.cohort(str(profile.id))


@router.get("/recommendations", response_model=list[RecommendationOut])
def recommendations(
    profile: OwnProfile, limit: int = Query(6, ge=1, le=20)
) -> list[dict]:
    """Personalised next actions, each with the graph path that justifies it.

    Ranked by this patient's own attribution for the underlying factor, the
    intervention's expected effect, and an effort discount. Only modifiable
    factors are considered, so nothing here asks someone to change their age or
    family history.
    """
    return personalization.recommendations(str(profile.id), limit)


@router.get("/factors")
def factors(profile: OwnProfile) -> list[dict]:
    """The risk factors currently derived from this patient's profile."""
    return personalization.factors(str(profile.id))


@router.get("/graph-timeline")
def graph_timeline(
    profile: OwnProfile, days: int = Query(180, ge=1, le=3650)
) -> list[dict]:
    """Answers, assessments and scans interleaved in one chronological list."""
    return personalization.timeline(str(profile.id), days)


@router.post("/assistant", response_model=AssistantResponse)
def ask(payload: AssistantRequest, db: DbSession, profile: OwnProfile) -> dict:
    """Answer from the reviewed knowledge graph.

    Retrieval with templated responses, not a language model, so every sentence
    traces to a seeded node and the assistant cannot invent a clinical claim.
    """
    return assistant_service.answer(db, profile, payload.question)


@router.get("/assistant/prompts", response_model=list[str])
def prompts(db: DbSession, profile: OwnProfile) -> list[str]:
    return assistant_service.suggested_prompts(db, profile)
