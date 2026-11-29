"""Education quiz, streaks and the Bloodstream Run leaderboard."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class QuizQuestion(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "quiz_questions"

    prompt: Mapped[str] = mapped_column(Text)
    #: plain list of answer strings; the index into it is the answer
    options: Mapped[list[str]] = mapped_column(JSON, default=list)
    correct_index: Mapped[int] = mapped_column(Integer)
    explanation: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(60), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    #: "bank" (reviewed, admin-authored) or "ai" (generated for one user's round).
    #: AI rows stay inactive so they never enter the shared daily set.
    source: Mapped[str] = mapped_column(String(10), default="bank", server_default="bank")
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    #: "choice" (four options) or "myth" (Myth / Fact).
    kind: Mapped[str] = mapped_column(
        String(10), default="choice", server_default="choice"
    )
    difficulty: Mapped[str | None] = mapped_column(String(10))
    image_key: Mapped[str | None] = mapped_column(String(40))
    #: A surprising, true fact revealed after the answer.
    twist: Mapped[str | None] = mapped_column(Text)
    #: One short reason per option: why it is right, or why it is wrong.
    option_explanations: Mapped[list[str] | None] = mapped_column(JSON)
    #: The round's myth-buster, where the intuitive answer is wrong. Worth double.
    is_plot_twist: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )


class QuizAttempt(UUIDMixin, Base):
    __tablename__ = "quiz_attempts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    #: ``[{"question_id": "...", "chosen_index": 2, "correct": false}]``
    answers: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    score: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    played_on: Mapped[date] = mapped_column(Date, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Streak(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "streaks"
    __table_args__ = (UniqueConstraint("user_id", "kind", name="uq_streak_kind"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    #: e.g. "quiz"
    kind: Mapped[str] = mapped_column(String(32))
    current_days: Mapped[int] = mapped_column(Integer, default=0)
    best_days: Mapped[int] = mapped_column(Integer, default=0)
    last_day: Mapped[date | None] = mapped_column(Date)


class GameScore(UUIDMixin, Base):
    __tablename__ = "game_scores"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    game: Mapped[str] = mapped_column(String(32), default="bloodstream_run", index=True)
    score: Mapped[int] = mapped_column(Integer, index=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
