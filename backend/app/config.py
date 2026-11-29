"""Application settings, read from the environment (see .env.example)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

#: repository root, so model paths work whether run from backend/ or via Docker
ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT / ".env", ROOT / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- app --------------------------------------------------------------- #
    app_name: str = "GlucoSphere API"
    api_prefix: str = "/api/v1"
    environment: str = "development"
    debug: bool = True
    #: NoDecode is required: without it pydantic-settings JSON-decodes any
    #: complex-typed env value at the source, so the comma-separated form that
    #: .env and docker-compose both use raises before the validator below ever
    #: runs. NoDecode hands the raw string to that validator instead.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default=["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # --- postgres ---------------------------------------------------------- #
    database_url: str = "postgresql+psycopg://glucosphere:glucosphere@localhost:5432/glucosphere"

    # --- neo4j ------------------------------------------------------------- #
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "glucosphere"
    neo4j_database: str = "neo4j"
    #: The graph is a rebuildable projection. When it is unreachable the API must
    #: still accept answers and recompute risk, losing only personalisation.
    neo4j_required: bool = False

    # --- auth -------------------------------------------------------------- #
    secret_key: str = "change-me-in-production"
    algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 14

    # --- Language model (chat, via Groq) ----------------------------------- #
    #: Empty means the chat answers from the reviewed knowledge graph only.
    groq_api_key: str = ""
    llm_model: str = "openai/gpt-oss-120b"
    llm_messages_per_10_minutes: int = 30
    #: Policy classifier for the input and output safety guards.
    guard_model: str = "openai/gpt-oss-safeguard-20b"
    #: A slow guard is skipped (the rule-based guard still applies).
    guard_timeout_s: float = 5.0
    #: Have the guard model review each finished reply as well.
    guard_review_output: bool = True

    # --- storage ----------------------------------------------------------- #
    storage_dir: Path = ROOT / "backend" / "storage"
    max_upload_bytes: int = 12 * 1024 * 1024  # 12 MB

    # --- models ------------------------------------------------------------ #
    models_dir: Path = ROOT / "models"
    lifestyle_model_path: Path | None = None
    clinical_model_path: Path | None = None
    retinopathy_torchscript_path: Path | None = None
    retinopathy_checkpoint_path: Path | None = None
    retinopathy_meta_path: Path | None = None
    #: The reported metrics were measured with TTA on, so it is the default.
    retinopathy_tta_default: bool = True
    #: Bounded pool: a CPU DenseNet forward pass must not block the event loop,
    #: and unbounded concurrency would thrash a laptop.
    inference_workers: int = 2

    # --- risk engine ------------------------------------------------------- #
    #: How many questions the profile bot may queue at once.
    question_batch_size: int = 3
    #: Cohort queries refuse to report below this many peers, so an individual
    #: cannot be re-identified from a comparison.
    min_cohort_size: int = 20

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("database_url")
    @classmethod
    def _use_psycopg(cls, value: str) -> str:
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value.removeprefix("postgresql://")
        return value

    # --- derived paths ----------------------------------------------------- #

    @property
    def lifestyle_model(self) -> Path:
        return self.lifestyle_model_path or (
            self.models_dir / "lifestyle" / "lifestyle_model.pkl"
        )

    @property
    def clinical_model(self) -> Path:
        return self.clinical_model_path or (
            self.models_dir / "clinical" / "diabetes_model_v3.pkl"
        )

    @property
    def lifestyle_importance(self) -> Path:
        return self.models_dir / "lifestyle" / "feature_importance.json"

    @property
    def retinopathy_torchscript(self) -> Path:
        return self.retinopathy_torchscript_path or (
            self.models_dir / "retinopathy" / "best_dr_model_torchscript.pt"
        )

    @property
    def retinopathy_checkpoint(self) -> Path:
        return self.retinopathy_checkpoint_path or (
            self.models_dir / "retinopathy" / "best_dr_model.pth"
        )

    @property
    def retinopathy_meta(self) -> Path:
        return self.retinopathy_meta_path or (
            self.models_dir / "retinopathy" / "model_meta.json"
        )

    @property
    def media_dir(self) -> Path:
        return self.storage_dir / "media"

    @property
    def scans_dir(self) -> Path:
        return self.storage_dir / "scans"

    @property
    def reports_dir(self) -> Path:
        return self.storage_dir / "reports"

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production and settings.secret_key == "change-me-in-production":
        raise RuntimeError(
            "SECRET_KEY is still the default. Set a real secret before running "
            "in production."
        )
    return settings


settings = get_settings()
