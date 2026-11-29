"""Medical reports: the route by which lab values enter and unlock the
clinical tier."""

from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.deps import DbSession, OwnProfile
from app.models import MedicalReport, Notification, NotificationKind, ReportKind
from app.schemas import AssessmentResponse, ReportOut, ReportRequest
from app.services import risk as risk_service
from app.services import storage

router = APIRouter(prefix="/reports", tags=["reports"])

#: The form asks for blood pressure as one field, e.g. "120/80".
_BP = re.compile(r"^\s*(\d{2,3})\s*/\s*(\d{2,3})\s*$")


def _to_out(report: MedicalReport) -> dict:
    return {
        "id": report.id,
        "kind": report.kind.value,
        "report_date": report.report_date,
        "doctor": report.doctor,
        "hba1c": report.hba1c,
        "fasting_glucose": report.fasting_glucose,
        "systolic_bp": report.systolic_bp,
        "diastolic_bp": report.diastolic_bp,
        "weight_kg": report.weight_kg,
        "created_at": report.created_at,
        "has_pdf": bool(report.pdf_path),
    }


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def create_report(
    payload: ReportRequest, db: DbSession, profile: OwnProfile
) -> dict:
    """Save a report from the form, then rescore.

    Supplying HbA1c here is what makes the clinical tier run at all, so the
    rescore happens in the same request and the UI can show the badge unlock
    immediately.
    """
    systolic = diastolic = None
    if payload.blood_pressure:
        match = _BP.match(payload.blood_pressure)
        if match is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                'Blood pressure should look like "120/80".',
            )
        systolic, diastolic = int(match.group(1)), int(match.group(2))
        if systolic <= diastolic:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "The upper reading should be higher than the lower one.",
            )

    report = MedicalReport(
        profile_id=profile.id,
        kind=ReportKind.form,
        report_date=payload.report_date,
        doctor=payload.doctor,
        diabetes_type=payload.diabetes_type,
        diagnosis_year=payload.diagnosis_year,
        hba1c=payload.hba1c,
        fasting_glucose=payload.fasting_glucose,
        total_cholesterol=payload.total_cholesterol,
        creatinine=payload.creatinine,
        uric_acid=payload.uric_acid,
        systolic_bp=systolic,
        diastolic_bp=diastolic,
        weight_kg=payload.weight_kg,
        medications=payload.medications,
        notes=payload.notes,
    )
    db.add(report)
    if payload.diabetes_type:
        profile.diabetes_type = payload.diabetes_type
    db.add(Notification(
        user_id=profile.user_id,
        kind=NotificationKind.report_saved,
        title="Report saved",
        body=(
            "Your clinically verified score has been updated."
            if payload.hba1c is not None else
            "Add an HbA1c result to unlock the clinically verified score."
        ),
        payload={"report_id": None},
    ))
    db.commit()
    db.refresh(report)

    risk_service.run_assessment(db, profile, trigger="report")
    return _to_out(report)


@router.post("/pdf", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def upload_pdf(
    db: DbSession,
    profile: OwnProfile,
    file: UploadFile = File(..., description="A PDF report"),
) -> dict:
    """Store a PDF report.

    Nothing is extracted from it: the clinical tier needs structured values, and
    guessing them from a PDF would put invented numbers into a risk score. The
    UI asks for the key figures on the form instead.
    """
    path, _ = storage.save_report_pdf(file)
    report = MedicalReport(
        profile_id=profile.id,
        kind=ReportKind.pdf,
        pdf_path=storage.relative(path),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return _to_out(report)


@router.get("", response_model=list[ReportOut])
def list_reports(db: DbSession, profile: OwnProfile) -> list[dict]:
    reports = db.scalars(
        select(MedicalReport)
        .where(MedicalReport.profile_id == profile.id)
        .order_by(MedicalReport.created_at.desc())
    ).all()
    return [_to_out(report) for report in reports]


@router.get("/latest", response_model=ReportOut | None)
def latest(db: DbSession, profile: OwnProfile) -> dict | None:
    report = db.scalar(
        select(MedicalReport)
        .where(MedicalReport.profile_id == profile.id)
        .order_by(MedicalReport.created_at.desc())
        .limit(1)
    )
    return _to_out(report) if report else None


@router.get("/{report_id}/pdf")
def download_pdf(
    report_id: uuid.UUID, db: DbSession, profile: OwnProfile
) -> FileResponse:
    report = db.get(MedicalReport, report_id)
    if report is None or report.profile_id != profile.id or not report.pdf_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    return FileResponse(
        storage.absolute(report.pdf_path), media_type="application/pdf"
    )


@router.post("/rescore", response_model=AssessmentResponse)
def rescore(db: DbSession, profile: OwnProfile) -> dict:
    return risk_service.run_assessment(db, profile, trigger="report-rescore")
