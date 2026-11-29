"""v1 API router."""

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    assessments,
    auth,
    chat,
    community,
    dashboard,
    gamification,
    insights,
    profile,
    questions,
    reports,
    scans,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(questions.router)
api_router.include_router(assessments.router)
api_router.include_router(scans.router)
api_router.include_router(reports.router)
api_router.include_router(dashboard.router)
api_router.include_router(insights.router)
api_router.include_router(chat.router)
api_router.include_router(community.router)
api_router.include_router(gamification.router)
api_router.include_router(admin.router)

__all__ = ["api_router"]
