"""Admin: question bank CRUD, user administration, model monitoring."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select

from app.api.v1.community import news_out
from app.deps import DbSession, require_admin, require_clinician
from app.graph.repositories import personalization
from app.ml.registry import registry
from app.models import (
    Assessment,
    ClinicianPatient,
    DRScan,
    ForumTopic,
    NewsArticle,
    Notification,
    NotificationKind,
    PatientProfile,
    ProfileAnswer,
    QuestionBank,
    QuizQuestion,
    Role,
    Tier,
    User,
)
from app.schemas import PatientSummaryOut, QuestionBankIn, QuestionBankOut
from app.services import media
from app.services import questions as question_service

router = APIRouter(prefix="/admin", tags=["admin"])

AdminUser = Annotated[User, Depends(require_admin)]
ClinicianUser = Annotated[User, Depends(require_clinician)]


# --------------------------------------------------------------------------- #
# Question bank
# --------------------------------------------------------------------------- #


def _to_out(db: DbSession, question: QuestionBank) -> dict:
    answered = db.scalar(
        select(func.count(func.distinct(ProfileAnswer.profile_id)))
        .where(ProfileAnswer.question_code == question.code)
    ) or 0
    return {
        "id": question.id, "code": question.code, "text": question.text,
        "topic": question.topic, "answer_type": question.answer_type.value,
        "tier": question.tier.value, "feature": question.feature,
        "options": question.options or [], "unit": question.unit,
        "minimum": question.minimum, "maximum": question.maximum,
        "ttl_days": question.ttl_days,
        "information_value": question.information_value,
        "information_value_source": question.information_value_source,
        "help_text": question.help_text, "is_active": question.is_active,
        "alert_on_publish": question.alert_on_publish,
        "answered_count": int(answered),
    }


@router.get("/questions", response_model=list[QuestionBankOut])
def list_questions(db: DbSession, _: AdminUser) -> list[dict]:
    questions = db.scalars(
        select(QuestionBank).order_by(QuestionBank.order_hint, QuestionBank.code)
    ).all()
    return [_to_out(db, question) for question in questions]


@router.post("/questions", response_model=QuestionBankOut,
             status_code=status.HTTP_201_CREATED)
def create_question(
    payload: QuestionBankIn, db: DbSession, admin: AdminUser
) -> dict:
    """Publish a question, optionally alerting everyone who has not answered it.

    A ``feature`` may only name a column the loaded models actually accept.
    Letting an admin invent one would create answers that silently never reach
    a model, which looks like the question working.
    """
    if db.scalar(select(QuestionBank).where(QuestionBank.code == payload.code)):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A question with that code already exists"
        )

    if payload.feature:
        import nhanes_mapping as nm

        if payload.feature not in nm.BY_NAME:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"{payload.feature!r} is not a model feature. Leave it empty "
                "for a profiling-only question.",
            )

    question = QuestionBank(
        code=payload.code,
        text=payload.text,
        topic=payload.topic,
        answer_type=payload.answer_type,
        tier=Tier(payload.tier),
        feature=payload.feature,
        options=[{"label": label, "value": label} for label in payload.options],
        unit=payload.unit,
        minimum=payload.minimum,
        maximum=payload.maximum,
        ttl_days=payload.ttl_days,
        information_value=payload.information_value,
        information_value_source="admin",
        help_text=payload.help_text,
        is_active=payload.is_active,
        alert_on_publish=payload.alert_on_publish,
        created_by_id=admin.id,
    )
    db.add(question)
    db.commit()
    db.refresh(question)

    if payload.alert_on_publish and payload.is_active:
        _alert_unanswered(db, question)

    question_service.push_bank_to_graph(db)
    return _to_out(db, question)


def _alert_unanswered(db: DbSession, question: QuestionBank) -> int:
    """Notify every patient who has not answered this question yet.

    This is what fires the template's "1 new profile question" alert dialog.
    """
    answered = select(ProfileAnswer.profile_id).where(
        ProfileAnswer.question_code == question.code
    )
    profiles = db.scalars(
        select(PatientProfile).where(PatientProfile.id.notin_(answered))
    ).all()
    for profile in profiles:
        db.add(Notification(
            user_id=profile.user_id,
            kind=NotificationKind.new_question,
            title="1 new profile question",
            body=question.text,
            payload={"question_code": question.code},
        ))
    db.commit()
    return len(profiles)


@router.patch("/questions/{question_id}", response_model=QuestionBankOut)
def update_question(
    question_id: uuid.UUID, payload: QuestionBankIn, db: DbSession, _: AdminUser
) -> dict:
    question = db.get(QuestionBank, question_id)
    if question is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found")

    for field in ("text", "topic", "unit", "minimum", "maximum", "ttl_days",
                  "information_value", "help_text", "is_active",
                  "alert_on_publish"):
        setattr(question, field, getattr(payload, field))
    question.answer_type = payload.answer_type
    question.tier = Tier(payload.tier)
    # Keep the model value behind each existing label. Rewriting "Yes" -> "Yes"
    # would stop the answer reaching the model without any error.
    values = {o["label"]: o["value"] for o in question.options or []}
    unknown = [label for label in payload.options if label not in values]
    if question.feature and unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"This question feeds the risk model, so its options are fixed: {unknown}",
        )
    question.options = [
        {"label": label, "value": values.get(label, label)} for label in payload.options
    ]
    db.commit()
    if payload.alert_on_publish and payload.is_active:
        _alert_unanswered(db, question)
    db.refresh(question)
    question_service.push_bank_to_graph(db)
    return _to_out(db, question)


@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(
    question_id: uuid.UUID, db: DbSession, _: AdminUser
) -> None:
    """Deactivate rather than delete.

    Answers reference the question code, and the timeline must keep explaining
    what a patient was asked. A hard delete would orphan that history.
    """
    question = db.get(QuestionBank, question_id)
    if question is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found")
    question.is_active = False
    db.commit()
    question_service.push_bank_to_graph(db)


@router.post("/questions/resync")
def resync_bank(db: DbSession, _: AdminUser) -> dict:
    """Re-generate the bank from ml/nhanes_mapping.py and re-rank from SHAP."""
    values = registry.information_values("lifestyle")
    count = question_service.sync_bank(db, values)
    question_service.push_bank_to_graph(db)
    return {"questions": count, "information_values": len(values)}


# --------------------------------------------------------------------------- #
# Patients (clinician + admin)
# --------------------------------------------------------------------------- #


@router.get("/patients", response_model=list[PatientSummaryOut])
def list_patients(
    db: DbSession,
    user: ClinicianUser,
    limit: int = Query(50, ge=1, le=200),
) -> list[dict]:
    """Admins see everyone; a clinician sees only their assigned patients."""
    query = select(PatientProfile, User).join(User, User.id == PatientProfile.user_id)
    if user.role is Role.clinician:
        assigned = select(ClinicianPatient.patient_id).where(
            ClinicianPatient.clinician_id == user.id
        )
        query = query.where(PatientProfile.user_id.in_(assigned))

    out: list[dict] = []
    for profile, patient in db.execute(query.limit(limit)).all():
        latest = db.scalar(
            select(Assessment)
            .where(
                Assessment.profile_id == profile.id,
                Assessment.tier == Tier.lifestyle,
            )
            .order_by(Assessment.created_at.desc())
            .limit(1)
        )
        scan = db.scalar(
            select(DRScan)
            .where(DRScan.profile_id == profile.id)
            .order_by(DRScan.created_at.desc())
            .limit(1)
        )
        out.append({
            "profile_id": profile.id,
            "name": patient.full_name,
            "email": patient.email,
            "risk_band": profile.risk_band,
            "latest_probability": latest.probability if latest else None,
            "completeness": latest.profile_completeness if latest else 0.0,
            "last_activity": latest.created_at if latest else None,
            "latest_scan_class": scan.predicted_class.value if scan else None,
        })
    out.sort(key=lambda row: row["latest_probability"] or 0, reverse=True)
    return out


@router.post("/patients/{patient_user_id}/assign", status_code=201)
def assign_patient(
    patient_user_id: uuid.UUID,
    clinician_id: uuid.UUID,
    db: DbSession,
    _: AdminUser,
) -> dict:
    patient = db.get(User, patient_user_id)
    clinician = db.get(User, clinician_id)
    if patient is None or clinician is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if clinician.role not in (Role.clinician, Role.admin):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "That user is not a clinician"
        )
    existing = db.scalar(
        select(ClinicianPatient).where(
            ClinicianPatient.clinician_id == clinician_id,
            ClinicianPatient.patient_id == patient_user_id,
        )
    )
    if existing is None:
        db.add(ClinicianPatient(
            clinician_id=clinician_id, patient_id=patient_user_id
        ))
        db.commit()
    return {"assigned": True}


# --------------------------------------------------------------------------- #
# Users and monitoring
# --------------------------------------------------------------------------- #


@router.get("/users")
def list_users(
    db: DbSession, _: AdminUser, limit: int = Query(50, ge=1, le=200)
) -> dict:
    total = db.scalar(select(func.count(User.id))) or 0
    users = db.scalars(
        select(User).order_by(User.created_at.desc()).limit(limit)
    ).all()
    return {
        "total": int(total),
        "shown": len(users),
        "users": [
            {
                "id": str(u.id), "email": u.email, "name": u.full_name,
                "role": u.role.value, "is_active": u.is_active,
                "created_at": u.created_at,
            }
            for u in users
        ],
    }


@router.patch("/users/{user_id}/role")
def set_role(
    user_id: uuid.UUID, role: Role, db: DbSession, admin: AdminUser
) -> dict:
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if target.id == admin.id and role is not Role.admin:
        # Otherwise the last admin can lock everyone out of administration.
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "You cannot remove your own admin role",
        )
    target.role = role
    db.commit()
    return {"id": str(target.id), "role": target.role.value}


@router.get("/models")
def models(_: AdminUser) -> dict:
    from app.ml.dr_model import retinopathy

    return {
        "risk": registry.describe(),
        "retinopathy": retinopathy.describe(),
        "information_values": registry.information_values("lifestyle"),
    }


@router.post("/graph/rebuild-similarity")
def rebuild_similarity(_: AdminUser) -> dict:
    """Recompute every SIMILAR_TO edge.

    Batch work, not a request-time computation: all-pairs similarity is
    quadratic, so this belongs on a schedule and is exposed here for seeding and
    for forcing a refresh after a bulk import.
    """
    return {"edges": personalization.rebuild_similarity()}


# --------------------------------------------------------------------------- #
# Quiz, news and forum content
# --------------------------------------------------------------------------- #


class QuizIn(BaseModel):
    prompt: str = Field(min_length=4)
    options: list[str] = Field(min_length=2, max_length=6)
    correct_index: int = Field(ge=0)
    explanation: str = Field(min_length=1)
    category: str = Field(min_length=2, max_length=60)

    @model_validator(mode="after")
    def _index_in_range(self) -> QuizIn:
        if self.correct_index >= len(self.options):
            raise ValueError("The correct answer must be one of the options")
        return self


class NewsIn(BaseModel):
    title: str = Field(min_length=4, max_length=300)
    category: str = Field(min_length=2, max_length=60)
    summary: str = Field(min_length=4)
    body: str = Field(min_length=4)
    author: str = Field(min_length=2, max_length=120)
    image_name: str | None = None


def _quiz_out(q: QuizQuestion) -> dict:
    return {"id": str(q.id), "prompt": q.prompt, "options": q.options,
            "correct_index": q.correct_index, "explanation": q.explanation,
            "category": q.category, "is_active": q.is_active}


@router.get("/quiz")
def list_quiz(db: DbSession, _: AdminUser) -> list[dict]:
    rows = db.scalars(select(QuizQuestion).where(QuizQuestion.is_active.is_(True))
                      .order_by(QuizQuestion.created_at.desc())).all()
    return [_quiz_out(row) for row in rows]


@router.post("/quiz", status_code=201)
def create_quiz(payload: QuizIn, db: DbSession, _: AdminUser) -> dict:
    row = QuizQuestion(**payload.model_dump(), is_active=True)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _quiz_out(row)


@router.patch("/quiz/{row_id}")
def update_quiz(row_id: uuid.UUID, payload: QuizIn, db: DbSession, _: AdminUser) -> dict:
    row = _get(db, QuizQuestion, row_id)
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    db.commit()
    return _quiz_out(row)


@router.delete("/quiz/{row_id}", status_code=204)
def retire_quiz(row_id: uuid.UUID, db: DbSession, _: AdminUser) -> None:
    _get(db, QuizQuestion, row_id).is_active = False
    db.commit()


def _get(db: DbSession, model: type, row_id: uuid.UUID):
    row = db.get(model, row_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return row


@router.post("/news", status_code=201)
def create_news(payload: NewsIn, db: DbSession, _: AdminUser) -> dict:
    base = re.sub(r"[^a-z0-9]+", "-", payload.title.lower()).strip("-")[:120] or "article"
    row = NewsArticle(**payload.model_dump(exclude={"image_name"}),
                      slug=f"{base}-{uuid.uuid4().hex[:6]}",
                      image_name=media.check(payload.image_name),
                      published_at=datetime.now(UTC), is_published=True)
    db.add(row)
    db.commit()
    db.refresh(row)
    return news_out(row)


@router.patch("/news/{row_id}")
def update_news(row_id: uuid.UUID, payload: NewsIn, db: DbSession, _: AdminUser) -> dict:
    row = _get(db, NewsArticle, row_id)
    for key, value in payload.model_dump(exclude={"image_name"}).items():
        setattr(row, key, value)
    if payload.image_name:
        row.image_name, row.image_credit = media.check(payload.image_name), None
    db.commit()
    return news_out(row)


@router.delete("/news/{row_id}", status_code=204)
def unpublish_news(row_id: uuid.UUID, db: DbSession, _: AdminUser) -> None:
    _get(db, NewsArticle, row_id).is_published = False
    db.commit()


@router.delete("/topics/{row_id}", status_code=204)
def delete_topic(row_id: uuid.UUID, db: DbSession, _: AdminUser) -> None:
    db.delete(_get(db, ForumTopic, row_id))
    db.commit()
