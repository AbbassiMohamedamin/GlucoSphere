"""The patient's own profile and notifications."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.deps import CurrentUser, DbSession, OwnProfile
from app.models import Notification
from app.schemas import ProfileOut, UserOut
from app.services import questions as question_service
from app.services import risk as risk_service

router = APIRouter(prefix="/profile", tags=["profile"])


class ProfileUpdate(BaseModel):
    diabetes_type: str | None = Field(default=None, max_length=32)
    monitoring: str | None = Field(default=None, max_length=32)
    treatment: str | None = Field(default=None, max_length=32)


class ProfileEnvelope(BaseModel):
    user: UserOut
    profile: ProfileOut
    completeness: dict
    feature_values: dict
    missing_features: list[str]


@router.get("", response_model=ProfileEnvelope)
def get_profile(db: DbSession, user: CurrentUser, profile: OwnProfile) -> dict:
    """Everything the settings and profile screens need in one call."""
    from app.ml import features as feat

    values = risk_service.collect_values(db, profile)
    return {
        "user": user,
        "profile": profile,
        "completeness": question_service.completeness(db, profile),
        "feature_values": values,
        "missing_features": feat.missing_askable(values, "lifestyle"),
    }


@router.patch("", response_model=ProfileOut)
def update_profile(
    payload: ProfileUpdate, db: DbSession, profile: OwnProfile
) -> dict:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    return profile


@router.get("/notifications")
def notifications(
    db: DbSession, user: CurrentUser, unread_only: bool = True
) -> list[dict]:
    query = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    rows = db.scalars(
        query.order_by(Notification.created_at.desc()).limit(50)
    ).all()
    return [
        {
            "id": str(row.id), "kind": row.kind.value, "title": row.title,
            "body": row.body, "payload": row.payload,
            "created_at": row.created_at, "read_at": row.read_at,
        }
        for row in rows
    ]
