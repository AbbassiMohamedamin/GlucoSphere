"""Shared FastAPI dependencies: the current user, roles and ownership.

Ownership is enforced here rather than in each handler. A patient-scoped route
declares ``profile: PatientProfile = Depends(require_profile_access)`` and gets a
profile it is allowed to touch, or a 403 - so a new endpoint cannot forget the
check.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthError, decode_token
from app.db.session import get_db
from app.models import ClinicianPatient, PatientProfile, Role, User

bearer = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_token(credentials.credentials, "access")
    except AuthError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Malformed token") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account is unavailable")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[User], User]:
    """Dependency factory restricting a route to the given roles."""

    def dependency(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Your account does not have access to this resource",
            )
        return user

    return dependency


require_admin = require_roles(Role.admin)
require_clinician = require_roles(Role.clinician, Role.admin)


def get_own_profile(db: DbSession, user: CurrentUser) -> PatientProfile:
    """The caller's own profile, created on demand.

    Created lazily because a patient exists before they have answered anything,
    and every patient-facing screen needs somewhere to hang that from.
    """
    profile = db.scalar(
        select(PatientProfile).where(PatientProfile.user_id == user.id)
    )
    if profile is None:
        profile = PatientProfile(user_id=user.id)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


OwnProfile = Annotated[PatientProfile, Depends(get_own_profile)]


def may_access_profile(db: Session, user: User, profile: PatientProfile) -> bool:
    if user.role is Role.admin:
        return True
    if profile.user_id == user.id:
        return True
    if user.role is Role.clinician:
        # A clinician sees assigned patients only - the role alone is not
        # enough, or one clinician account could enumerate every patient.
        return db.scalar(
            select(ClinicianPatient.id).where(
                ClinicianPatient.clinician_id == user.id,
                ClinicianPatient.patient_id == profile.user_id,
            )
        ) is not None
    return False


def require_profile_access(
    db: DbSession,
    user: CurrentUser,
    profile_id: Annotated[uuid.UUID, Path(description="Patient profile id")],
) -> PatientProfile:
    profile = db.get(PatientProfile, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
    if not may_access_profile(db, user, profile):
        # Deliberately the same message as a missing profile would give, so the
        # endpoint cannot be used to test whether a profile id exists.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
    return profile


AccessibleProfile = Annotated[PatientProfile, Depends(require_profile_access)]


def paginate(
    limit: int = 20, offset: int = 0
) -> Iterator[tuple[int, int]]:
    yield max(1, min(limit, 100)), max(0, offset)
