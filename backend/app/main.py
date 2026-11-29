"""GlucoSphere API entry point."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1 import api_router
from app.config import settings
from app.db.session import engine
from app.graph.driver import graph
from app.ml.dr_model import retinopathy
from app.ml.registry import registry
from app.schemas import HealthOut

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
)
# The Bolt driver logs every frame at DEBUG, which buries everything else when
# the app runs in debug mode. Its warnings and errors still come through.
for noisy in ("neo4j", "neo4j.io", "neo4j.pool", "httpx"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

DESCRIPTION = """
Two-tier diabetes risk scoring, retinopathy screening and Neo4j personalisation.

**The two risk tiers are not interchangeable.**

* `lifestyle` is lab-free, trained here on NHANES adults 20+, and is the score
  the dashboard tracks. Answering profile questions moves it.
* `clinical` is the shipped `diabetes_model_v3.pkl`. It needs lab values, and its
  headline AUC of 0.962 is inflated by label leakage: `hba1c_category` encodes
  "HbA1c in the diabetic range" while the label is a physician diabetes
  diagnosis. Do not present it to users as predictive accuracy.

Retinopathy results are a screening aid: 82% accurate on held-out images, and
weaker for the Mild, Severe and Proliferative grades.
"""


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Models are loaded once here rather than per request: the clinical ensemble
    # alone is 41 MB.
    registry.load()
    retinopathy.load()
    graph.connect()
    if graph.available:
        graph.apply_schema()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    yield
    graph.close()
    registry.shutdown()
    retinopathy.shutdown()


app = FastAPI(
    title=settings.app_name,
    description=DESCRIPTION,
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_prefix)


@app.get("/health", response_model=HealthOut, tags=["meta"])
def health() -> dict:
    """Readiness, component by component.

    A missing component is reported rather than fatal: the graph being down
    costs personalisation only, and a missing lifestyle model means it has not
    been trained yet (``make train``), not that the service is broken.
    """
    database: dict = {"connected": False}
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        database = {"connected": True, "url": settings.database_url.split("@")[-1]}
    except Exception as exc:
        database = {"connected": False, "error": str(exc)}

    risk_models = registry.describe()
    degraded = (
        not database["connected"]
        or not risk_models.get("lifestyle", {}).get("loaded")
    )
    return {
        "status": "degraded" if degraded else "ok",
        "environment": settings.environment,
        "database": database,
        "graph": graph.describe(),
        "risk_models": risk_models,
        "retinopathy": retinopathy.describe(),
    }


@app.get("/", tags=["meta"])
def root() -> dict:
    return {
        "name": settings.app_name,
        "docs": "/docs",
        "health": "/health",
        "api": settings.api_prefix,
    }
