import uuid
from collections.abc import Callable, Coroutine
from datetime import datetime, timezone
from typing import Any

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.models.user import User, UserSession
from app.security.tokens import TokenError, decode_token

VALID_ROLES = frozenset({"ADMIN", "DOCTOR", "TRIAGE_NURSE", "RECEPTION"})


def normalize_role(role: str) -> str:
    cleaned = (role or "").strip().upper()
    if cleaned == "NURSE":
        return "TRIAGE_NURSE"
    if cleaned not in VALID_ROLES:
        raise ValueError(
            f"Invalid role '{role}'. Allowed roles: ADMIN, DOCTOR, TRIAGE_NURSE, RECEPTION."
        )
    return cleaned


async def _get_authenticated_user(
    access_token: str | None,
    db: AsyncSession,
) -> tuple[User, UserSession]:
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing access token cookie.",
        )

    try:
        payload = decode_token(access_token, expected_type="access")
        user_id = uuid.UUID(payload["sub"])
        session_id = uuid.UUID(payload["sid"])
    except (TokenError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc) or "Invalid access token.",
        ) from exc

    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(User, UserSession)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            User.id == user_id,
            User.is_active.is_(True),
            UserSession.id == session_id,
            UserSession.revoked.is_(False),
            UserSession.expires_at > now,
        )
    )
    row = result.first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid, expired, or revoked.",
        )
    return row[0], row[1]


async def get_current_active_session(
    access_token_cookie: str | None = Cookie(default=None, alias=settings.ACCESS_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
) -> tuple[User, UserSession]:
    return await _get_authenticated_user(access_token_cookie, db)


async def get_current_user(
    session_pair: tuple[User, UserSession] = Depends(get_current_active_session),
) -> User:
    return session_pair[0]


def require_roles(*allowed_roles: str) -> Callable[..., Coroutine[Any, Any, User]]:
    normalized_allowed = {normalize_role(r) for r in allowed_roles}

    async def role_guard(current_user: User = Depends(get_current_user)) -> User:
        user_role = normalize_role(current_user.role)
        if user_role not in normalized_allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Access denied for role '{user_role}'. "
                    f"Required roles: {', '.join(sorted(normalized_allowed))}."
                ),
            )
        return current_user

    return role_guard