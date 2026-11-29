"""ORM models.

Imported for their side effect of registering on ``Base.metadata`` - Alembic's
autogenerate and ``Base.metadata.create_all`` both need every model imported
before they run, so this module is the single place that guarantees it.
"""

from app.db.base import Base
from app.models.clinical import (
    Assessment,
    AuditLog,
    DRClass,
    DRScan,
    GlucoseReading,
    MedicalReport,
    ReportKind,
    RiskBand,
)
from app.models.community import ForumPost, ForumTopic, NewsArticle, PostLike
from app.models.conversation import AssistantConversation
from app.models.gamification import GameScore, QuizAttempt, QuizQuestion, Streak
from app.models.profile import (
    AnswerSource,
    AnswerType,
    Notification,
    NotificationKind,
    PatientProfile,
    ProfileAnswer,
    QuestionBank,
    Tier,
)
from app.models.user import ClinicianPatient, RefreshToken, Role, User

__all__ = [
    "AnswerSource", "AnswerType", "Assessment", "AssistantConversation", "AuditLog", "Base",
    "ClinicianPatient", "DRClass", "DRScan", "ForumPost", "ForumTopic",
    "GameScore", "GlucoseReading", "MedicalReport", "NewsArticle",
    "Notification", "NotificationKind", "PatientProfile", "PostLike",
    "ProfileAnswer", "QuestionBank", "QuizAttempt", "QuizQuestion",
    "RefreshToken", "ReportKind", "RiskBand", "Role", "Streak", "Tier", "User",
]
