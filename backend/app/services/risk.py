"""Risk scoring and the answer -> recompute -> timeline flow.

Two tiers, with different jobs:

* **lifestyle** - lab-free, recomputed on every answer. This is the tracked
  score and the dashboard trend.
* **clinical** - the shipped ``diabetes_model_v3.pkl``. Runs only when HbA1c is
  available, and is presented as a separate verified reading rather than merged
  into the trend. Without HbA1c its output is mostly imputation, so we return
  ``None`` instead of a number that looks real.

Order of operations when an answer arrives is in :func:`on_answer`. The one
invariant worth stating: **Postgres first, graph second**. The answer and the new
assessment are committed before anything touches Neo4j, so a graph outage costs
personalisation and nothing else.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.graph.repositories import projection
from app.ml import features as feat
from app.ml.registry import registry
from app.models import (
    Assessment,
    MedicalReport,
    Notification,
    NotificationKind,
    PatientProfile,
    RiskBand,
    Tier,
)
from app.services import questions as question_service

logger = logging.getLogger(__name__)

#: Features the clinical tier needs that only a lab report supplies.
LAB_FEATURES = ("hba1c", "total_cholesterol", "creatinine", "uric_acid")


# --------------------------------------------------------------------------- #
# Gathering inputs
# --------------------------------------------------------------------------- #


def collect_values(db: Session, profile: PatientProfile) -> dict[str, Any]:
    """Current feature values: latest answers, overlaid with the latest report.

    A report wins over a self-reported answer for the same feature, because a
    lab number is better evidence than a recollection.
    """
    values = dict(question_service.feature_values(db, profile.id))

    report = db.scalar(
        select(MedicalReport)
        .where(MedicalReport.profile_id == profile.id)
        .order_by(MedicalReport.created_at.desc())
        .limit(1)
    )
    if report is not None:
        for field in ("hba1c", "total_cholesterol", "creatinine", "uric_acid",
                      "systolic_bp", "diastolic_bp"):
            value = getattr(report, field, None)
            if value is not None:
                values[field] = float(value)
    return values


def _band(label: str) -> RiskBand:
    return {"low": RiskBand.low, "moderate": RiskBand.moderate}.get(
        label, RiskBand.high
    )


# --------------------------------------------------------------------------- #
# Scoring
# --------------------------------------------------------------------------- #


def score_tier(
    values: dict[str, Any], tier: str, explain: bool = True
) -> dict[str, Any] | None:
    """Score one tier, or ``None`` if it cannot meaningfully run."""
    if not registry.available(tier):  # type: ignore[arg-type]
        return None
    if tier == "clinical" and not feat.has_clinical_inputs(values):
        return None
    try:
        return registry.predict_sync(tier, values, explain=explain)  # type: ignore[arg-type]
    except Exception:
        logger.exception("scoring failed for tier %s", tier)
        return None


def persist_assessment(
    db: Session,
    profile: PatientProfile,
    result: dict[str, Any],
    completeness: float,
    trigger: str,
) -> Assessment:
    assessment = Assessment(
        profile_id=profile.id,
        tier=Tier(result["tier"]),
        probability=result["probability"],
        threshold=result["threshold"],
        label=result["label"],
        band=_band(result["band"]),
        drivers=result.get("drivers") or [],
        missing_features=result.get("missing_features") or [],
        profile_completeness=completeness,
        model_version=result.get("model_version"),
        trigger=trigger,
    )
    db.add(assessment)
    if result["tier"] == "lifestyle":
        profile.risk_band = result["band"]
    db.commit()
    db.refresh(assessment)
    return assessment


# --------------------------------------------------------------------------- #
# Risk factors (graph projection)
# --------------------------------------------------------------------------- #


def derive_factors(values: dict[str, Any]) -> list[dict[str, Any]]:
    """Apply the graph's EVIDENCES rules to the patient's values.

    The thresholds live in ``seed/knowledge.cypher`` rather than here, so the
    graph and the API cannot disagree about what counts as obesity. If the graph
    is unreachable we return nothing rather than guess with a second copy of the
    thresholds.
    """
    rules = projection.factor_rules()
    if not rules:
        return []

    matched: dict[str, dict[str, Any]] = {}
    for rule in rules:
        feature = rule.get("feature")
        value = values.get(feature)
        if value is None:
            continue
        kind = rule.get("rule")
        threshold = rule.get("threshold")
        allowed = rule.get("values")

        hit = False
        if kind == "gte" and threshold is not None:
            hit = float(value) >= float(threshold)
        elif kind == "lt" and threshold is not None:
            hit = float(value) < float(threshold)
        elif kind == "eq" and threshold is not None:
            hit = float(value) == float(threshold)
        elif kind == "in" and allowed:
            hit = int(value) in [int(a) for a in allowed]

        if not hit:
            continue
        code = rule["code"]
        # Several features can evidence one factor; keep the first and record
        # which feature triggered it so the UI can explain the link.
        matched.setdefault(code, {
            "code": code,
            "value": float(value),
            "derived_from": feature,
        })
    return list(matched.values())


# --------------------------------------------------------------------------- #
# The flow
# --------------------------------------------------------------------------- #


def run_assessment(
    db: Session, profile: PatientProfile, trigger: str, explain: bool = True
) -> dict[str, Any]:
    """Score both tiers, persist what ran, and project into the graph."""
    values = collect_values(db, profile)
    completeness = question_service.completeness(db, profile)

    out: dict[str, Any] = {
        "lifestyle": None,
        "clinical": None,
        "completeness": completeness,
        "clinical_locked": not feat.has_clinical_inputs(values),
        "clinical_unlock_hint": (
            "Add an HbA1c result on the medical report page to unlock the "
            "clinically verified score."
        ),
    }

    for tier in ("lifestyle", "clinical"):
        result = score_tier(values, tier, explain=explain)
        if result is None:
            continue
        assessment = persist_assessment(
            db, profile, result, completeness["weighted"], trigger
        )
        payload = dict(result)
        payload["id"] = str(assessment.id)
        payload["created_at"] = assessment.created_at
        out[tier] = payload

        _project_assessment(profile, assessment, values)

    _project_factors(profile, values)
    return out


def _project_assessment(
    profile: PatientProfile, assessment: Assessment, values: dict[str, Any]
) -> None:
    """Idempotent graph write. Logged, never raised - Postgres already has it."""
    try:
        projection.upsert_patient(
            str(profile.id),
            age_group=age_group_for(values.get("age")),
            gender=int(values["gender"]) if values.get("gender") else None,
            risk_band=profile.risk_band,
        )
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
    except Exception:
        logger.exception("graph projection failed for assessment %s", assessment.id)


def _project_factors(profile: PatientProfile, values: dict[str, Any]) -> None:
    try:
        if projection.factor_rules():
            projection.replace_factors(str(profile.id), derive_factors(values))
    except Exception:
        logger.exception("graph factor projection failed for %s", profile.id)


def age_group_for(age: float | None) -> str | None:
    """Cohort bucket. Mirrors the model's own right-closed age_group bins, so a
    cohort and the model's age feature always agree on which group someone is in.
    """
    if age is None:
        return None
    if age <= 30:
        return "<30"
    if age <= 45:
        return "30-45"
    if age <= 60:
        return "45-60"
    return "60+"


def on_answer(
    db: Session,
    profile: PatientProfile,
    answer: Any,
    question: Any,
) -> dict[str, Any]:
    """Everything that follows an answer, in order.

    1. the answer row is already committed by the caller
    2. project the answer into the graph (idempotent)
    3. rebuild the feature frame and rescore both tiers
    4. append the assessment rows - this is the new trend point
    5. re-derive the patient's risk factors
    6. raise a notification if the risk band changed
    """
    previous_band = profile.risk_band

    try:
        values = collect_values(db, profile)
        projection.upsert_patient(
            str(profile.id),
            age_group=age_group_for(values.get("age")),
            gender=int(values["gender"]) if values.get("gender") else None,
            risk_band=previous_band,
        )
        projection.record_answer(str(profile.id), {
            "id": str(answer.id),
            "question_code": question.code,
            "value_raw": answer.value_raw,
            "value_norm": answer.value_norm,
            "answered_at": answer.answered_at.isoformat(),
            "source": answer.source.value,
        })
    except Exception:
        logger.exception("graph projection failed for answer %s", answer.id)

    result = run_assessment(db, profile, trigger=f"answer:{question.code}")

    lifestyle = result.get("lifestyle")
    if lifestyle and previous_band and lifestyle["band"] != previous_band:
        db.add(Notification(
            user_id=profile.user_id,
            kind=NotificationKind.risk_changed,
            title=f"Your risk band changed to {lifestyle['band']}",
            body=(
                "This followed your latest answer. Open your dashboard to see "
                "what is driving it."
            ),
            payload={"from": previous_band, "to": lifestyle["band"]},
        ))
        db.commit()

    return result


def timeline(
    db: Session, profile: PatientProfile, tier: str = "lifestyle", days: int = 180
) -> list[dict[str, Any]]:
    """The dashboard trend, read from Postgres (the source of truth)."""
    cutoff = datetime.now(UTC).timestamp() - days * 86400
    rows = db.scalars(
        select(Assessment)
        .where(
            Assessment.profile_id == profile.id,
            Assessment.tier == Tier(tier),
        )
        .order_by(Assessment.created_at)
    ).all()
    return [
        {
            "id": str(row.id),
            "at": row.created_at,
            "probability": row.probability,
            "threshold": row.threshold,
            "band": row.band.value,
            "drivers": row.drivers,
            "completeness": row.profile_completeness,
            "trigger": row.trigger,
        }
        for row in rows
        if row.created_at.timestamp() >= cutoff
    ]
