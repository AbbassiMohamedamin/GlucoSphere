"""Project Postgres rows into the graph.

Shared by the seeder and by ``app/reproject.py`` so the two cannot drift: a
freshly seeded graph and a reprojected one are the same graph.

Every write is idempotent (MERGE on the row's UUID), so running this twice
converges rather than duplicating.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.graph.repositories import projection
from app.models import (
    Assessment,
    DRScan,
    PatientProfile,
    ProfileAnswer,
    QuestionBank,
)
from app.services import risk as risk_service

logger = logging.getLogger(__name__)


def project_patient(
    db: Session, profile: PatientProfile, known_codes: set[str] | None = None
) -> dict[str, int]:
    """Project one patient's profile, answers, assessments, scans and factors.

    ``known_codes`` is the set of question codes that exist in the graph; an
    answer to a question the graph does not know cannot be linked, and MERGE
    would otherwise create a bare Question node with no text.
    """
    counts = {"answers": 0, "assessments": 0, "scans": 0, "factors": 0}
    values = risk_service.collect_values(db, profile)

    projection.upsert_patient(
        str(profile.id),
        age_group=risk_service.age_group_for(values.get("age")),
        gender=int(values["gender"]) if values.get("gender") else None,
        risk_band=profile.risk_band,
    )

    answers = db.scalars(
        select(ProfileAnswer)
        .where(ProfileAnswer.profile_id == profile.id)
        .order_by(ProfileAnswer.answered_at)
    ).all()
    for answer in answers:
        if known_codes is not None and answer.question_code not in known_codes:
            continue
        projection.record_answer(str(profile.id), {
            "id": str(answer.id),
            "question_code": answer.question_code,
            "value_raw": answer.value_raw,
            "value_norm": answer.value_norm,
            "answered_at": answer.answered_at.isoformat(),
            "source": answer.source.value,
        })
        counts["answers"] += 1

    assessments = db.scalars(
        select(Assessment)
        .where(Assessment.profile_id == profile.id)
        .order_by(Assessment.created_at)
    ).all()
    for assessment in assessments:
        projection.record_assessment(
            str(profile.id),
            {
                "id": str(assessment.id),
                "tier": assessment.tier.value,
                "probability": assessment.probability,
                "threshold": assessment.threshold,
                "label": assessment.label,
                "band": assessment.band.value,
                "created_at": assessment.created_at.isoformat(),
            },
            assessment.drivers or [],
        )
        counts["assessments"] += 1

    scans = db.scalars(
        select(DRScan)
        .where(DRScan.profile_id == profile.id)
        .order_by(DRScan.created_at)
    ).all()
    for scan in scans:
        projection.record_scan(str(profile.id), {
            "id": str(scan.id),
            "dr_class": scan.predicted_class.value,
            "severity": scan.severity,
            "confidence": scan.confidence,
            "created_at": scan.created_at.isoformat(),
        })
        counts["scans"] += 1

    # HAS_FACTOR is what the cohort and recommendation queries traverse, so it
    # must exist before similarity is built or every patient looks unrelated.
    factors = risk_service.derive_factors(values)
    if factors:
        projection.replace_factors(str(profile.id), factors)
        counts["factors"] = len(factors)

    return counts


def project_all(db: Session, log_every: int = 20) -> dict[str, int]:
    """Project every patient. Returns totals."""
    known_codes = {
        code for (code,) in db.execute(select(QuestionBank.code)).all()
    }
    profiles = db.scalars(select(PatientProfile)).all()

    totals = {"patients": 0, "answers": 0, "assessments": 0, "scans": 0,
              "factors": 0}
    for index, profile in enumerate(profiles, start=1):
        counts = project_patient(db, profile, known_codes)
        totals["patients"] += 1
        for key, value in counts.items():
            totals[key] += value
        if log_every and index % log_every == 0:
            logger.info("  projected %d/%d patients", index, len(profiles))

    return totals


def summarise(totals: dict[str, Any]) -> str:
    return (
        f"{totals['patients']} patients, {totals['answers']} answers, "
        f"{totals['assessments']} assessments, {totals['scans']} scans, "
        f"{totals['factors']} risk factors"
    )
