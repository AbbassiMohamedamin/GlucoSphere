"""Risk assessments and the tracked timeline."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.deps import AccessibleProfile, DbSession, OwnProfile
from app.ml.registry import registry
from app.schemas import AssessmentResponse, TimelinePoint
from app.services import risk as risk_service
from app.services import xai

router = APIRouter(prefix="/assessments", tags=["risk"])


@router.post("/run", response_model=AssessmentResponse)
def run(db: DbSession, profile: OwnProfile) -> dict:
    """Rescore now, from the current profile, and append a timeline point."""
    return risk_service.run_assessment(db, profile, trigger="manual")


@router.get("/current", response_model=AssessmentResponse)
def current(db: DbSession, profile: OwnProfile) -> dict:
    """Score without recording a point, for a page load."""
    values = risk_service.collect_values(db, profile)
    from app.ml import features as feat
    from app.services import questions as question_service

    out: dict = {
        "lifestyle": risk_service.score_tier(values, "lifestyle"),
        "clinical": risk_service.score_tier(values, "clinical"),
        "completeness": question_service.completeness(db, profile),
        "clinical_locked": not feat.has_clinical_inputs(values),
        "clinical_unlock_hint": (
            "Add an HbA1c result on the medical report page to unlock the "
            "clinically verified score."
        ),
    }
    return out


@router.get("/timeline", response_model=list[TimelinePoint])
def timeline(
    db: DbSession,
    profile: OwnProfile,
    tier: str = Query("lifestyle", pattern="^(lifestyle|clinical)$"),
    days: int = Query(180, ge=1, le=3650),
) -> list[dict]:
    return risk_service.timeline(db, profile, tier=tier, days=days)


@router.get("/models")
def models() -> dict:
    """What each tier is and is not.

    Exposed so the UI can show the caveats next to the numbers - in particular
    that the clinical model's headline AUC is inflated by label leakage.
    """
    return registry.describe()


@router.get("/of/{profile_id}/timeline", response_model=list[TimelinePoint])
def timeline_for(
    db: DbSession,
    profile: AccessibleProfile,
    tier: str = Query("lifestyle", pattern="^(lifestyle|clinical)$"),
    days: int = Query(180, ge=1, le=3650),
) -> list[dict]:
    """A clinician's view of an assigned patient's trend."""
    return risk_service.timeline(db, profile, tier=tier, days=days)


# --------------------------------------------------------------------------- #
# Explainable AI
# --------------------------------------------------------------------------- #


def _need_model() -> None:
    if not registry.available("lifestyle"):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "The risk model is not loaded")


@router.get("/explain")
async def explain(db: DbSession, profile: OwnProfile) -> dict[str, Any]:
    """Why the score is what it is: drivers, suggestions, simulator, model card."""
    _need_model()
    values = risk_service.collect_values(db, profile)
    return await asyncio.to_thread(xai.explain, values)


class WhatIfIn(BaseModel):
    #: feature -> value; numbers for measurements, 1 (Yes) or 2 (No) for habits.
    overrides: dict[str, float] = Field(default_factory=dict, max_length=12)


@router.post("/what-if")
async def what_if(
    payload: WhatIfIn, db: DbSession, profile: OwnProfile
) -> dict[str, Any]:
    """Re-run the model with some answers changed. Nothing is saved."""
    _need_model()
    values = risk_service.collect_values(db, profile)
    try:
        return await asyncio.to_thread(xai.what_if, values, payload.overrides)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
