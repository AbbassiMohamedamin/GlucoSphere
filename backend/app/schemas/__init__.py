"""Pydantic v2 request/response models."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

ORM = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Auth
# --------------------------------------------------------------------------- #


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    accepted_terms: bool = Field(
        description="Must be true: the user has to acknowledge that this "
                    "platform does not replace medical advice.",
    )

    @field_validator("password")
    @classmethod
    def _has_a_digit(cls, value: str) -> str:
        # Matches the hint the sign-up screen already shows the user.
        if not any(character.isdigit() for character in value):
            raise ValueError("Password must contain at least one number")
        return value

    @field_validator("accepted_terms")
    @classmethod
    def _must_accept(cls, value: bool) -> bool:
        if not value:
            raise ValueError("You must accept the terms to create an account")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class UserOut(BaseModel):
    model_config = ORM

    id: uuid.UUID
    email: EmailStr
    first_name: str
    last_name: str
    role: str
    initials: str


# --------------------------------------------------------------------------- #
# Profile and questions
# --------------------------------------------------------------------------- #


class ProfileOut(BaseModel):
    model_config = ORM

    id: uuid.UUID
    diabetes_type: str | None
    monitoring: str | None
    treatment: str | None
    risk_band: str | None


class QuestionOut(BaseModel):
    code: str
    text: str
    topic: str
    answer_type: Literal["single", "multi", "number", "text"]
    options: list[str] = []
    unit: str | None = None
    minimum: float | None = None
    maximum: float | None = None
    help_text: str | None = None
    information_value: float = 0.0
    need: float = 0.0
    is_new: bool = False


class NextQuestionsOut(BaseModel):
    source: Literal["graph", "postgres"]
    questions: list[QuestionOut]


class AnswerRequest(BaseModel):
    #: A label for choice questions, a number for numeric ones.
    value: Any


class FactOut(BaseModel):
    code: str
    topic: str
    question: str
    answer: str
    unit: str | None = None
    answered_at: datetime
    stale: bool


class CompletenessOut(BaseModel):
    weighted: float
    answered_count: int
    total_count: int
    label: str


# --------------------------------------------------------------------------- #
# Risk
# --------------------------------------------------------------------------- #


class DriverOut(BaseModel):
    feature: str
    shap: float
    direction: str
    rank: int
    method: str | None = None


class RiskOut(BaseModel):
    id: str | None = None
    tier: str
    probability: float
    threshold: float
    label: int
    band: str
    drivers: list[DriverOut] = []
    missing_features: list[str] = []
    model_version: str | None = None
    created_at: datetime | None = None


class AssessmentResponse(BaseModel):
    lifestyle: RiskOut | None = None
    clinical: RiskOut | None = None
    completeness: CompletenessOut
    clinical_locked: bool
    clinical_unlock_hint: str


class TimelinePoint(BaseModel):
    id: str
    at: datetime
    probability: float
    threshold: float
    band: str
    drivers: list[DriverOut] = []
    completeness: float
    trigger: str | None = None


class AnswerResponse(BaseModel):
    answer_id: uuid.UUID
    assessment: AssessmentResponse
    next_questions: list[QuestionOut] = []


# --------------------------------------------------------------------------- #
# Retinopathy
# --------------------------------------------------------------------------- #


class ScanOut(BaseModel):
    model_config = ORM

    id: uuid.UUID
    predicted_class: str
    severity: int
    confidence: float
    probabilities: list[float]
    expected_severity: float
    tta_used: bool
    created_at: datetime
    label: str | None = None
    class_names: list[str] = []
    has_gradcam: bool = False


class ScanExplanationOut(BaseModel):
    stage_code: str
    stage_name: str | None = None
    severity: int | None = None
    what_it_means: str | None = None
    confidence: float | None = None
    next_stage: str | None = None
    next_stage_description: str | None = None
    typical_onset_years: int | None = None
    your_drivers: list[dict[str, Any]] = []
    what_you_can_do: list[dict[str, Any]] = []
    disclaimer: str


# --------------------------------------------------------------------------- #
# Medical reports
# --------------------------------------------------------------------------- #


class ReportRequest(BaseModel):
    report_date: date | None = None
    doctor: str | None = Field(default=None, max_length=200)
    diabetes_type: str | None = None
    diagnosis_year: int | None = Field(default=None, ge=1900, le=2100)
    hba1c: float | None = Field(default=None, ge=3.5, le=17.5)
    fasting_glucose: float | None = Field(default=None, ge=20, le=600)
    total_cholesterol: float | None = Field(default=None, ge=69, le=813)
    creatinine: float | None = Field(default=None, ge=0.29, le=17.41)
    uric_acid: float | None = Field(default=None, ge=0.7, le=12.4)
    blood_pressure: str | None = Field(
        default=None, description='As on the form, e.g. "120/80"'
    )
    weight_kg: float | None = Field(default=None, ge=20, le=400)
    medications: str | None = None
    notes: str | None = None


class ReportOut(BaseModel):
    model_config = ORM

    id: uuid.UUID
    kind: str
    report_date: date | None
    doctor: str | None
    hba1c: float | None
    fasting_glucose: float | None
    systolic_bp: int | None
    diastolic_bp: int | None
    weight_kg: float | None
    created_at: datetime
    has_pdf: bool = False


# --------------------------------------------------------------------------- #
# Dashboard and insights
# --------------------------------------------------------------------------- #


class GlucoseReadingIn(BaseModel):
    value_mg_dl: float = Field(ge=20, le=600)
    context: str | None = None
    taken_at: datetime | None = None


class KpiOut(BaseModel):
    key: str
    label: str
    value: str
    detail: str | None = None
    tone: Literal["neutral", "good", "warn", "bad"] = "neutral"
    progress: float | None = None


class DashboardOut(BaseModel):
    greeting: str
    kpis: list[KpiOut]
    risk: AssessmentResponse
    timeline: list[TimelinePoint]
    glucose_today: list[dict[str, Any]]
    unread_questions: int
    notifications: list[dict[str, Any]]
    latest_scan: ScanOut | None = None
    news: list[dict[str, Any]] = []
    forum: list[dict[str, Any]] = []
    tip: str | None = None


class CohortOut(BaseModel):
    available: bool
    cohort_size: int
    minimum_cohort_size: int | None = None
    reason: str | None = None
    my_probability: float | None = None
    cohort_mean: float | None = None
    delta: float | None = None
    shared_factors: list[dict[str, Any]] = []
    cohort_only_factors: list[dict[str, Any]] = []


class RecommendationOut(BaseModel):
    code: str
    name: str
    category: str
    effort: str
    description: str | None = None
    evidence_level: str | None = None
    expected_effect: float | None = None
    because_of: str
    because_of_name: str
    your_value: float | None = None
    from_features: list[str] = []
    content: list[dict[str, Any]] = []
    trace: list[str] = []
    priority: float


# --------------------------------------------------------------------------- #
# Assistant
# --------------------------------------------------------------------------- #


class AssistantRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class AssistantResponse(BaseModel):
    intent: str
    text: str
    sources: list[dict[str, Any]] = []
    disclaimer: str


# --------------------------------------------------------------------------- #
# Community
# --------------------------------------------------------------------------- #


class NewsOut(BaseModel):
    model_config = ORM

    id: uuid.UUID
    slug: str
    title: str
    category: str
    summary: str
    author: str
    published_at: datetime
    image_url: str | None = None
    image_credit: str | None = None
    read_minutes: int = 2


class NewsDetailOut(NewsOut):
    body: str


class TopicOut(BaseModel):
    model_config = ORM

    id: uuid.UUID
    title: str
    category: str
    body: str
    reply_count: int
    last_activity_at: datetime | None
    created_at: datetime
    author_name: str | None = None
    image_url: str | None = None
    is_mine: bool = False


class TopicCreate(BaseModel):
    title: str = Field(min_length=4, max_length=300)
    category: str = Field(min_length=2, max_length=60)
    body: str = Field(min_length=1, max_length=5000)
    image_name: str | None = None


class PostOut(BaseModel):
    model_config = ORM

    id: uuid.UUID
    body: str
    like_count: int
    created_at: datetime
    parent_id: uuid.UUID | None = None
    author_name: str | None = None
    liked_by_me: bool = False
    image_url: str | None = None
    is_mine: bool = False


class PostCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    image_name: str | None = None
    parent_id: uuid.UUID | None = None


# --------------------------------------------------------------------------- #
# Gamification
# --------------------------------------------------------------------------- #


class QuizQuestionOut(BaseModel):
    model_config = ORM

    id: uuid.UUID
    prompt: str
    options: list[str]
    category: str


class QuizAnswerIn(BaseModel):
    question_id: uuid.UUID
    chosen_index: int = Field(ge=0, le=9)


class QuizCheckOut(BaseModel):
    correct: bool
    correct_index: int
    explanation: str
    #: One reason per option (AI rounds); None for reviewed-bank questions.
    option_explanations: list[str] | None = None
    twist: str | None = None
    source: str = "bank"
    is_plot_twist: bool = False


class QuizSubmitRequest(BaseModel):
    answers: list[QuizAnswerIn]


class QuizResultOut(BaseModel):
    score: int
    total: int
    streak_days: int
    best_streak: int
    details: list[dict[str, Any]]


class GameScoreIn(BaseModel):
    score: int = Field(ge=0, le=1_000_000)
    duration_seconds: int | None = Field(default=None, ge=0, le=86_400)


class LeaderboardRow(BaseModel):
    rank: int
    name: str
    score: int
    is_me: bool = False


# --------------------------------------------------------------------------- #
# Admin
# --------------------------------------------------------------------------- #


class QuestionBankIn(BaseModel):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9_]+$")
    text: str = Field(min_length=4)
    topic: str = Field(min_length=2, max_length=80)
    answer_type: Literal["single", "multi", "number", "text"]
    tier: Literal["lifestyle", "clinical", "both"] = "lifestyle"
    #: Admin-authored questions are free text and do not fill a model feature
    #: unless an admin explicitly names one that exists.
    feature: str | None = None
    options: list[str] = []
    unit: str | None = None
    minimum: float | None = None
    maximum: float | None = None
    ttl_days: int | None = Field(default=None, ge=1, le=3650)
    information_value: float = Field(default=0.1, ge=0, le=1)
    help_text: str | None = None
    alert_on_publish: bool = False
    is_active: bool = True


class QuestionBankOut(BaseModel):
    model_config = ORM

    id: uuid.UUID
    code: str
    text: str
    topic: str
    answer_type: str
    tier: str
    feature: str | None
    options: list[dict[str, Any]]
    unit: str | None
    minimum: float | None
    maximum: float | None
    ttl_days: int | None
    information_value: float
    information_value_source: str | None
    help_text: str | None
    is_active: bool
    alert_on_publish: bool
    answered_count: int = 0


class PatientSummaryOut(BaseModel):
    profile_id: uuid.UUID
    name: str
    email: EmailStr
    risk_band: str | None
    latest_probability: float | None
    completeness: float
    last_activity: datetime | None
    latest_scan_class: str | None = None


class HealthOut(BaseModel):
    status: str
    environment: str
    database: dict[str, Any]
    graph: dict[str, Any]
    risk_models: dict[str, Any]
    retinopathy: dict[str, Any]
