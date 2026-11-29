"""Private assistant conversations."""

import uuid

from sqlalchemy import ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin


class AssistantConversation(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "assistant_conversations"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(100))
    messages: Mapped[list[dict[str, str]]] = mapped_column(JSON)
