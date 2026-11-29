"""Assessments (the dashboard trend), retinopathy scans, reports and readings."""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin
from app.models.profile import Tier


class RiskBand(str, enum.Enum):
    low = "low"
    moderate = "moderate"
    high = "high"


class Assessment(UUIDMixin, TimestampMixin, Base):
    """One risk computation. **This table is the dashboard trend.**

    A row is appended every time an answer changes the feature vector, so the
    chart is a real history rather than a recomputed snapshot.
    """

    __tablename__ = "assessments"

    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    tier: Mapped[Tier] = mapped_column(Enum(Tier, name="assessment_tier"), index=True)
    probability: Mapped[float] = mapped_column(Float)
    threshold: Mapped[float] = mapped_column(Float)
    #: probability >= threshold
    label: Mapped[int] = mapped_column(Integer)
    band: Mapped[RiskBand] = mapped_column(Enum(RiskBand, name="risk_band"), index=True)
    #: ``[{"feature": "bmi", "shap": 0.08, "direction": "increases", "rank": 1}]``
    drivers: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    #: Which askable features were still missing, so the UI can be honest about
    #: how much of the score is imputation rather than the patient's own data.
    missing_features: Mapped[list[str]] = mapped_column(JSON, default=list)
    #: 0-1 weighted by information value; see services/questions.completeness
    profile_completeness: Mapped[float] = mapped_column(Float, default=0.0)
    model_version: Mapped[str | None] = mapped_column(String(120))
    #: what triggered it: an answer, a report, or an explicit run
    trigger: Mapped[str | None] = mapped_column(String(64))


class DRClass(str, enum.Enum):
    """Exactly the order the model's output layer was trained in."""

    no_dr = "No_DR"
    mild = "Mild"
    moderate = "Moderate"
    severe = "Severe"
    proliferate = "Proliferate_DR"


class DRScan(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "dr_scans"

    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    #: storage-relative path; never the client's filename
    image_path: Mapped[str] = mapped_column(String(400))
    gradcam_path: Mapped[str | None] = mapped_column(String(400))
    predicted_class: Mapped[DRClass] = mapped_column(
        Enum(DRClass, name="dr_class"), index=True
    )
    severity: Mapped[int] = mapped_column(Integer)
    confidence: Mapped[float] = mapped_column(Float)
    #: softmax over the 5 classes, in DRClass order
    probabilities: Mapped[list[float]] = mapped_column(JSON, default=list)
    #: sum(i * p_i): a smooth 0-4 score, better for a UI meter than argmax alone
    expected_severity: Mapped[float] = mapped_column(Float)
    tta_used: Mapped[bool] = mapped_column(default=False)
    model_version: Mapped[str | None] = mapped_column(String(120))


class ReportKind(str, enum.Enum):
    form = "form"
    pdf = "pdf"


class MedicalReport(UUIDMixin, TimestampMixin, Base):
    """Where lab values enter the system, unlocking the clinical tier."""

    __tablename__ = "medical_reports"

    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[ReportKind] = mapped_column(Enum(ReportKind, name="report_kind"))
    report_date: Mapped[date | None] = mapped_column(Date)
    doctor: Mapped[str | None] = mapped_column(String(200))
    diabetes_type: Mapped[str | None] = mapped_column(String(32))
    diagnosis_year: Mapped[int | None] = mapped_column(Integer)
    hba1c: Mapped[float | None] = mapped_column(Float)
    fasting_glucose: Mapped[float | None] = mapped_column(Float)
    total_cholesterol: Mapped[float | None] = mapped_column(Float)
    creatinine: Mapped[float | None] = mapped_column(Float)
    uric_acid: Mapped[float | None] = mapped_column(Float)
    systolic_bp: Mapped[int | None] = mapped_column(Integer)
    diastolic_bp: Mapped[int | None] = mapped_column(Integer)
    weight_kg: Mapped[float | None] = mapped_column(Float)
    medications: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    pdf_path: Mapped[str | None] = mapped_column(String(400))


class GlucoseReading(UUIDMixin, Base):
    __tablename__ = "glucose_readings"

    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    value_mg_dl: Mapped[float] = mapped_column(Float)
    #: e.g. fasting / after-meal / random
    context: Mapped[str | None] = mapped_column(String(32))
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class AuditLog(UUIDMixin, Base):
    __tablename__ = "audit_log"

    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(80), index=True)
    subject_type: Mapped[str | None] = mapped_column(String(64))
    subject_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
