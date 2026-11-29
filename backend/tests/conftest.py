"""Test fixtures.

Tests run against SQLite rather than Postgres so the suite needs no running
stack. That is fine for everything here: nothing depends on a Postgres-specific
feature, and the parts that genuinely need Neo4j are skipped when it is absent
rather than mocked, because a mocked graph would prove nothing about the Cypher.
"""

from __future__ import annotations

import os
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml"))

# Must be set before app.config is imported anywhere.
_DB_FILE = Path(tempfile.gettempdir()) / "glucosphere_test.db"
os.environ.setdefault("DATABASE_URL", f"sqlite+pysqlite:///{_DB_FILE.as_posix()}")
# Never the developer's own graph or API key: tests create patients and chat.
os.environ["NEO4J_URI"] = "bolt://127.0.0.1:1"
os.environ["GROQ_API_KEY"] = ""
os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("AUTO_SEED", "false")


@pytest.fixture(scope="session", autouse=True)
def _database() -> Iterator[None]:
    _DB_FILE.unlink(missing_ok=True)
    from app.db.session import engine
    from app.models import Base

    Base.metadata.create_all(engine)
    yield
    engine.dispose()
    _DB_FILE.unlink(missing_ok=True)


@pytest.fixture(scope="session")
def registry():
    """The loaded model registry. Skips the suite if models are missing."""
    from app.ml.registry import registry as instance

    instance.load()
    if not instance.available("lifestyle"):
        pytest.skip("lifestyle model not trained; run `make train`")
    return instance


@pytest.fixture(scope="session")
def client(_database):
    from app.main import app
    from fastapi.testclient import TestClient

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def questions_seeded(_database, registry):
    """A question bank, without the demo patients (which are slow to build)."""
    from app.db.session import SessionLocal
    from app.services import questions as question_service

    with SessionLocal() as db:
        question_service.sync_bank(db, registry.information_values("lifestyle"))
    return True


@pytest.fixture
def patient(client, questions_seeded) -> dict:
    """A freshly registered patient and their auth header."""
    import uuid

    email = f"patient-{uuid.uuid4().hex[:8]}@example.com"
    response = client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "testpass123",
        "first_name": "Test",
        "last_name": "Patient",
        "accepted_terms": True,
    })
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    return {
        "email": email,
        "token": token,
        "headers": {"Authorization": f"Bearer {token}"},
    }


@pytest.fixture(scope="session")
def graph_available() -> bool:
    from app.graph.driver import graph

    if not graph.available:
        graph.connect()
    return graph.available


@pytest.fixture(scope="session")
def aptos_image() -> Path:
    """A labelled fundus image, or skip."""
    import pandas as pd

    data = ROOT / "data" / "aptos2019-blindness-detection"
    if not (data / "train.csv").exists():
        pytest.skip("APTOS dataset not present")
    frame = pd.read_csv(data / "train.csv")
    row = frame[frame.diagnosis == 4].iloc[0]
    path = data / "train_images" / f"{row.id_code}.png"
    if not path.exists():
        pytest.skip("APTOS images not present")
    return path
