"""Retinopathy screening: upload a fundus image, get a graded result."""

from __future__ import annotations

import uuid
from contextlib import suppress

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.config import settings
from app.deps import DbSession, OwnProfile
from app.graph.repositories import personalization, projection
from app.ml.dr_model import CLASS_LABELS, CLASSES, retinopathy
from app.models import DRClass, DRScan, PatientProfile
from app.schemas import ScanExplanationOut, ScanOut
from app.services import storage

router = APIRouter(prefix="/scans", tags=["retinopathy"])

DISCLAIMER = (
    "This is an automated screening result, not a diagnosis. The model is about "
    "82% accurate overall and weaker for the middle grades. Always have a clinician "
    "review your eyes."
)


def _to_out(scan: DRScan) -> dict:
    return {
        "id": scan.id,
        "predicted_class": scan.predicted_class.value,
        "label": CLASS_LABELS.get(scan.predicted_class.value),
        "severity": scan.severity,
        "confidence": scan.confidence,
        "probabilities": scan.probabilities,
        "expected_severity": scan.expected_severity,
        "tta_used": scan.tta_used,
        "created_at": scan.created_at,
        "class_names": list(CLASSES),
        "has_gradcam": bool(scan.gradcam_path),
    }


@router.post("", response_model=ScanOut, status_code=status.HTTP_201_CREATED)
async def create_scan(
    db: DbSession,
    profile: OwnProfile,
    file: UploadFile = File(..., description="Fundus photograph (JPEG or PNG)"),
    tta: bool | None = Query(
        None,
        description="Test-time augmentation: more stable, ~4x slower on CPU.",
    ),
    gradcam: bool = Query(True, description="Also produce a Grad-CAM overlay"),
) -> dict:
    if not retinopathy.available:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The retinopathy model is not loaded on this server",
        )

    path, _ = storage.save_scan(file)
    try:
        result = await retinopathy.predict(path, tta=tta)
    except ValueError as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    scan = DRScan(
        profile_id=profile.id,
        image_path=storage.relative(path),
        predicted_class=DRClass(result["predicted_class"]),
        severity=result["severity"],
        confidence=result["confidence"],
        probabilities=result["probabilities"],
        expected_severity=result["expected_severity"],
        tta_used=result["tta_used"],
        model_version=result.get("model_version"),
    )
    db.add(scan)
    db.commit()
    db.refresh(scan)

    if gradcam:
        # Best effort: a heat map is an explanation, not the result, so a
        # failure here must not lose the grading the user is waiting for.
        with suppress(Exception):
            overlay = settings.scans_dir / f"{scan.id.hex}_cam.png"
            await retinopathy.gradcam(
                storage.absolute(scan.image_path), overlay,
                class_index=scan.severity,
            )
            scan.gradcam_path = storage.relative(overlay)
            db.commit()
            db.refresh(scan)

    # Same again for the graph: Postgres already has the scan, so a projection
    # failure costs personalisation and nothing the user is waiting on.
    with suppress(Exception):
        projection.record_scan(str(profile.id), {
            "id": str(scan.id),
            "dr_class": scan.predicted_class.value,
            "severity": scan.severity,
            "confidence": scan.confidence,
            "created_at": scan.created_at.isoformat(),
        })

    return _to_out(scan)


@router.get("", response_model=list[ScanOut])
def list_scans(db: DbSession, profile: OwnProfile, limit: int = 20) -> list[dict]:
    scans = db.scalars(
        select(DRScan)
        .where(DRScan.profile_id == profile.id)
        .order_by(DRScan.created_at.desc())
        .limit(min(limit, 100))
    ).all()
    return [_to_out(scan) for scan in scans]


def _own_scan(db: DbSession, profile: PatientProfile, scan_id: uuid.UUID) -> DRScan:
    scan = db.get(DRScan, scan_id)
    if scan is None or scan.profile_id != profile.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Scan not found")
    return scan


@router.get("/{scan_id}", response_model=ScanOut)
def get_scan(scan_id: uuid.UUID, db: DbSession, profile: OwnProfile) -> dict:
    return _to_out(_own_scan(db, profile, scan_id))


@router.get("/{scan_id}/image")
def get_image(scan_id: uuid.UUID, db: DbSession, profile: OwnProfile) -> FileResponse:
    scan = _own_scan(db, profile, scan_id)
    return FileResponse(storage.absolute(scan.image_path))


@router.get("/{scan_id}/gradcam")
def get_gradcam(
    scan_id: uuid.UUID, db: DbSession, profile: OwnProfile
) -> FileResponse:
    scan = _own_scan(db, profile, scan_id)
    if not scan.gradcam_path:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "No heat map was produced for this scan"
        )
    return FileResponse(storage.absolute(scan.gradcam_path))


@router.get("/{scan_id}/explain", response_model=ScanExplanationOut)
def explain(scan_id: uuid.UUID, db: DbSession, profile: OwnProfile) -> dict:
    """Link the predicted stage back to this patient's own risk drivers."""
    scan = _own_scan(db, profile, scan_id)
    found = personalization.explain_scan(str(profile.id), str(scan.id))

    if not found:
        # The graph may be unreachable, or the scan not yet projected. Answer
        # from Postgres rather than returning nothing.
        found = {
            "stage_code": scan.predicted_class.value,
            "stage_name": CLASS_LABELS.get(scan.predicted_class.value),
            "severity": scan.severity,
            "confidence": scan.confidence,
            "what_it_means": None,
            "your_drivers": [],
            "what_you_can_do": [],
        }
    found["disclaimer"] = DISCLAIMER
    return found
