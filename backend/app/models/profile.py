"""Patient profile, the question bank, answers and notifications."""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.user import User


class AnswerType(str, enum.Enum):
    single = "single"
    multi = "multi"
    number = "number"
    text = "text"


class Tier(str, enum.Enum):
    lifestyle = "lifestyle"
    clinical = "clinical"
    both = "both"


class PatientProfile(UUIDMixin, TimestampMixin, Base):
    """Per-patient container. Its ``id`` is the ``Patient.id`` in Neo4j."""

    __tablename__ = "patient_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    date_of_birth: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    diabetes_type: Mapped[str | None] = mapped_column(String(32))
    monitoring: Mapped[str | None] = mapped_column(String(32))
    treatment: Mapped[str | None] = mapped_column(String(32))
    #: Latest risk band, denormalised for cheap list views.
    risk_band: Mapped[str | None] = mapped_column(String(16), index=True)

    user: Mapped[User] = relationship(back_populates="profile")
    answers: Mapped[list[ProfileAnswer]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )


class QuestionBank(UUIDMixin, TimestampMixin, Base):
    """Admin-editable question definitions.

    Postgres owns this table; Neo4j holds a ``Question`` node projection used
    for traversal and selection. Seeded from ``ml/nhanes_mapping.py`` so a
    question can never disagree with the feature it fills.
    """

    __tablename__ = "question_bank"

    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    text: Mapped[str] = mapped_column(Text)
    topic: Mapped[str] = mapped_column(String(80))
    answer_type: Mapped[AnswerType] = mapped_column(Enum(AnswerType, name="answer_type"))
    tier: Mapped[Tier] = mapped_column(Enum(Tier, name="question_tier"))
    #: ``[{"label": "Yes", "value": 1.0}, ...]``; the value is what reaches the model
    options: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    feature: Mapped[str | None] = mapped_column(String(64), index=True)
    unit: Mapped[str | None] = mapped_column(String(16))
    minimum: Mapped[float | None] = mapped_column(Float)
    maximum: Mapped[float | None] = mapped_column(Float)
    #: NULL means the answer never goes stale (sex, family history).
    ttl_days: Mapped[int | None] = mapped_column(Integer)
    information_value: Mapped[float] = mapped_column(Float, default=0.1)
    #: Which model version ranked this question, so a stale ranking is visible.
    information_value_source: Mapped[str | None] = mapped_column(String(120))
    help_text: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    alert_on_publish: Mapped[bool] = mapped_column(Boolean, default=False)
    order_hint: Mapped[int] = mapped_column(Integer, default=100)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    @property
    def option_labels(self) -> list[str]:
        return [str(option.get("label")) for option in (self.options or [])]

    def normalize(self, raw: Any) -> Any:
        """Map a submitted answer onto the value the fitted encoder expects.

        Mirrors ``QuestionSpec.normalize`` in ``ml/nhanes_mapping.py``. The
        Yes/No convention is 1.0/2.0 floats, not booleans: passing ``True``
        would one-hot to all zeros without raising.
        """
        if raw is None or raw == "":
            return None
        if self.answer_type is AnswerType.multi:
            chosen = raw if isinstance(raw, list) else [raw]
            for item in chosen:
                if str(item) not in self.option_labels:
                    raise ValueError(f"{self.code}: {item!r} not in {self.option_labels}")
            return None  # a list is a profile fact, not a model feature
        if self.answer_type is AnswerType.single:
            table = {
                str(option.get("label")): option.get("value")
                for option in (self.options or [])
            }
            if str(raw) not in table:
                raise ValueError(f"{self.code}: {raw!r} not in {self.option_labels}")
            return table[str(raw)]
        if self.answer_type is AnswerType.number:
            value = float(raw)
            if self.minimum is not None and value < self.minimum:
                raise ValueError(f"{self.code}: {value} below minimum {self.minimum}")
            if self.maximum is not None and value > self.maximum:
                raise ValueError(f"{self.code}: {value} above maximum {self.maximum}")
            return value
        return None  # free text is recorded but never reaches a feature vector


class AnswerSource(str, enum.Enum):
    signup = "signup"
    bot = "bot"
    report = "report"
    admin = "admin"
    seed = "seed"


class ProfileAnswer(UUIDMixin, Base):
    """One answer, appended never updated.

    History is the product: the dashboard trend only means something if we can
    see what the patient said and when. Superseding an answer means inserting a
    newer row, so ``latest per feature`` is a query, not a mutation.
    """

    __tablename__ = "profile_answers"

    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    question_code: Mapped[str] = mapped_column(String(64), index=True)
    feature: Mapped[str | None] = mapped_column(String(64), index=True)
    #: exactly what the user chose or typed
    value_raw: Mapped[str | None] = mapped_column(Text)
    #: the model-ready value (1.0/2.0 for Yes/No, float for numbers, NULL for text)
    value_norm: Mapped[float | None] = mapped_column(Float)
    source: Mapped[AnswerSource] = mapped_column(
        Enum(AnswerSource, name="answer_source"), default=AnswerSource.bot
    )
    #: Stamped in Python, to the microsecond: the database clock can be as coarse
    #: as one second (SQLite), and two quick answers must still order correctly.
    answered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC),
        server_default=func.now(), index=True,
    )

    profile: Mapped[PatientProfile] = relationship(back_populates="answers")


class NotificationKind(str, enum.Enum):
    new_question = "new_question"
    scan_ready = "scan_ready"
    risk_changed = "risk_changed"
    report_saved = "report_saved"


class Notification(UUIDMixin, TimestampMixin, Base):
    """Drives the template's "1 new profile question" alert dialog."""

    __tablename__ = "notifications"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[NotificationKind] = mapped_column(
        Enum(NotificationKind, name="notification_kind"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    #: e.g. the question code to open
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
