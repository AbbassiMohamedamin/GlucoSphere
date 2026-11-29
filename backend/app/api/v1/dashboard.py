"""The dashboard payload, shaped to the template's widgets.

One request fills the whole screen: the template's four KPI tiles, the glucose
chart, the trend, the alert banner, and the news/forum strips. Assembling it
server-side keeps the front end from firing eight calls on every page load.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import select

from app.deps import CurrentUser, DbSession, OwnProfile
from app.ml import features as feat
from app.models import (
    DRScan,
    ForumTopic,
    GlucoseReading,
    NewsArticle,
    Notification,
    Streak,
)
from app.schemas import DashboardOut, GlucoseReadingIn
from app.services import media
from app.services import questions as question_service
from app.services import risk as risk_service

router = APIRouter(tags=["dashboard"])

#: Standard target band for time-in-range, in mg/dL.
TARGET_LOW, TARGET_HIGH = 70.0, 180.0

TIPS = [
    "Pairing carbohydrates with fibre or protein slows how fast glucose enters "
    "your blood.",
    "A ten-minute walk after a meal measurably blunts the glucose rise that "
    "follows it.",
    "Most dietary salt comes from processed food rather than the salt cellar.",
    "Fibre targets are easier to hit with pulses than with supplements.",
    "Diabetic eye screening catches changes long before you would notice them.",
]


def _greeting(now: datetime, name: str) -> str:
    hour = now.hour
    part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
    return f"Good {part}, {name}"


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: DbSession, user: CurrentUser, profile: OwnProfile) -> dict:
    now = datetime.now(UTC)

    values = risk_service.collect_values(db, profile)
    completeness = question_service.completeness(db, profile)
    risk = {
        "lifestyle": risk_service.score_tier(values, "lifestyle"),
        "clinical": risk_service.score_tier(values, "clinical"),
        "completeness": completeness,
        "clinical_locked": not feat.has_clinical_inputs(values),
        "clinical_unlock_hint": (
            "Add an HbA1c result on the medical report page to unlock the "
            "clinically verified score."
        ),
    }

    # --- glucose ----------------------------------------------------------- #
    since = now - timedelta(days=7)
    readings = db.scalars(
        select(GlucoseReading)
        .where(
            GlucoseReading.profile_id == profile.id,
            GlucoseReading.taken_at >= since,
        )
        .order_by(GlucoseReading.taken_at)
    ).all()
    today = [r for r in readings if r.taken_at.date() == now.date()]
    in_range = [r for r in readings if TARGET_LOW <= r.value_mg_dl <= TARGET_HIGH]
    time_in_range = (len(in_range) / len(readings)) if readings else None
    latest = readings[-1] if readings else None

    # --- streak ------------------------------------------------------------- #
    streak = db.scalar(
        select(Streak).where(Streak.user_id == user.id, Streak.kind == "quiz")
    )

    # --- KPI tiles, in the template's order --------------------------------- #
    kpis = []
    if latest is not None:
        tone = (
            "good" if TARGET_LOW <= latest.value_mg_dl <= TARGET_HIGH
            else "warn" if latest.value_mg_dl > TARGET_HIGH else "bad"
        )
        kpis.append({
            "key": "latest_glucose",
            "label": "Latest glucose",
            "value": f"{latest.value_mg_dl:.0f} mg/dL",
            "detail": "In range" if tone == "good" else "Outside range",
            "tone": tone,
        })
    else:
        kpis.append({
            "key": "latest_glucose",
            "label": "Latest glucose",
            "value": "No readings yet",
            "detail": "Add a reading to start tracking",
            "tone": "neutral",
        })

    kpis.append({
        "key": "time_in_range",
        "label": "Time in range, 7 days",
        "value": f"{time_in_range * 100:.0f}%" if time_in_range is not None else "-",
        "detail": f"Target {TARGET_LOW:.0f} to {TARGET_HIGH:.0f} mg/dL",
        "tone": (
            "neutral" if time_in_range is None
            else "good" if time_in_range >= 0.7
            else "warn" if time_in_range >= 0.5 else "bad"
        ),
        "progress": time_in_range,
    })

    lifestyle = risk.get("lifestyle")
    kpis.append({
        "key": "risk",
        "label": "Lifestyle risk score",
        "value": f"{lifestyle['probability'] * 100:.0f}%" if lifestyle else "-",
        "detail": (
            f"{lifestyle['band'].title()} band"
            if lifestyle else "Answer a few questions to get a score"
        ),
        "tone": (
            "neutral" if not lifestyle
            else {"low": "good", "moderate": "warn"}.get(lifestyle["band"], "bad")
        ),
        "progress": lifestyle["probability"] if lifestyle else None,
    })

    kpis.append({
        "key": "profile",
        "label": "Profile completed",
        "value": completeness["label"],
        "detail": "Weighted by how much each answer tells us",
        "tone": "good" if completeness["weighted"] >= 0.8 else "neutral",
        "progress": completeness["weighted"],
    })

    if streak is not None:
        kpis.append({
            "key": "streak",
            "label": "Quiz streak",
            "value": f"{streak.current_days} days",
            "detail": f"Best {streak.best_days}",
            "tone": "good" if streak.current_days > 0 else "neutral",
        })

    # --- alerts, scans, content --------------------------------------------- #
    notifications = db.scalars(
        select(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .order_by(Notification.created_at.desc())
        .limit(10)
    ).all()

    pending = question_service.next_questions(db, profile)
    unread_questions = sum(
        1 for q in pending["questions"] if q.get("is_new")
    )

    scan = db.scalar(
        select(DRScan)
        .where(DRScan.profile_id == profile.id)
        .order_by(DRScan.created_at.desc())
        .limit(1)
    )
    from app.api.v1.scans import _to_out as scan_out

    news = db.scalars(
        select(NewsArticle)
        .where(NewsArticle.is_published.is_(True))
        .order_by(NewsArticle.published_at.desc())
        .limit(2)
    ).all()
    topics = db.scalars(
        select(ForumTopic).order_by(ForumTopic.last_activity_at.desc().nulls_last())
        .limit(2)
    ).all()

    return {
        "greeting": _greeting(now, user.first_name),
        "kpis": kpis,
        "risk": risk,
        "timeline": risk_service.timeline(db, profile, "lifestyle", 180),
        "glucose_today": [
            {"at": r.taken_at, "value": r.value_mg_dl, "context": r.context}
            for r in today
        ],
        "unread_questions": unread_questions,
        "notifications": [
            {
                "id": str(n.id), "kind": n.kind.value, "title": n.title,
                "body": n.body, "payload": n.payload, "at": n.created_at,
            }
            for n in notifications
        ],
        "latest_scan": scan_out(scan) if scan else None,
        "news": [
            {
                "id": str(a.id), "slug": a.slug, "title": a.title,
                "category": a.category, "published_at": a.published_at,
                "author": a.author, "image_url": media.url(a.image_name),
            }
            for a in news
        ],
        "forum": [
            {
                "id": str(t.id), "title": t.title, "category": t.category,
                "reply_count": t.reply_count,
                "image_url": media.url(t.image_name),
            }
            for t in topics
        ],
        # Rotates daily rather than randomly, so it is stable within a day.
        "tip": TIPS[now.timetuple().tm_yday % len(TIPS)],
    }


@router.post("/glucose", status_code=201)
def add_reading(
    payload: GlucoseReadingIn, db: DbSession, profile: OwnProfile
) -> dict:
    reading = GlucoseReading(
        profile_id=profile.id,
        value_mg_dl=payload.value_mg_dl,
        context=payload.context,
        taken_at=payload.taken_at or datetime.now(UTC),
    )
    db.add(reading)
    db.commit()
    db.refresh(reading)
    return {
        "id": str(reading.id),
        "value_mg_dl": reading.value_mg_dl,
        "taken_at": reading.taken_at,
        "in_range": TARGET_LOW <= reading.value_mg_dl <= TARGET_HIGH,
    }


@router.post("/notifications/{notification_id}/read", status_code=204)
def mark_read(notification_id: str, db: DbSession, user: CurrentUser) -> None:
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id, Notification.user_id == user.id
        )
    )
    if notification is not None and notification.read_at is None:
        notification.read_at = datetime.now(UTC)
        db.commit()
