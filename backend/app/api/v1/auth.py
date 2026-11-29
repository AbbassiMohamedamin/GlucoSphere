"""Registration, login and token refresh."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.config import settings
from app.core.security import (
    AuthError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    token_fingerprint,
    verify_password,
)
from app.deps import CurrentUser, DbSession
from app.models import PatientProfile, RefreshToken, Role, User
from app.schemas import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue(db: DbSession, user: User) -> TokenResponse:
    access = create_access_token(user.id, user.role.value)
    refresh = create_refresh_token(user.id)
    db.add(RefreshToken(user_id=user.id, token_hash=token_fingerprint(refresh)))
    db.commit()
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_minutes * 60,
    )


@router.post("/register", response_model=TokenResponse,
             status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: DbSession) -> TokenResponse:
    existing = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    if existing is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "An account with that email already exists"
        )

    user = User(
        email=str(payload.email).lower(),
        password_hash=hash_password(payload.password),
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip(),
        role=Role.patient,
    )
    db.add(user)
    db.flush()
    # Every patient gets a profile immediately: its id is the graph's Patient.id,
    # and the profile bot needs somewhere to attach the first answer.
    db.add(PatientProfile(user_id=user.id))
    db.commit()
    db.refresh(user)
    return _issue(db, user)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: DbSession) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    # Same message either way, so the endpoint cannot be used to discover which
    # email addresses have accounts.
    invalid = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Email or password is incorrect"
    )
    if user is None or not verify_password(payload.password, user.password_hash):
        raise invalid
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is disabled")
    return _issue(db, user)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: DbSession) -> TokenResponse:
    try:
        claims = decode_token(payload.refresh_token, "refresh")
    except AuthError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc

    fingerprint = token_fingerprint(payload.refresh_token)
    record = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == fingerprint)
    )
    # A valid signature is not enough: the token must still be one we issued and
    # have not revoked, which is what makes logout meaningful.
    if record is None or record.revoked:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "That refresh token is no longer valid"
        )

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account is unavailable")

    # Rotate: the presented token is burned as the new pair is issued.
    record.revoked = True
    db.commit()
    assert str(user.id) == claims["sub"]
    return _issue(db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(user: CurrentUser, db: DbSession) -> None:
    for token in db.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user.id, RefreshToken.revoked.is_(False)
        )
    ).all():
        token.revoked = True
    db.commit()


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user
