import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy import asc
from app.schemas.auth import CreateStaffUserRequest
from app.security.rbac import _get_authenticated_user, normalize_role, require_roles

from app.core.config import settings
from app.core.database import get_db
from app.models.audit import AuditEvent
from app.models.user import User, UserSession
from app.schemas.auth import (
    BootstrapAdminRequest,
    DisableMfaRequest,
    LoginRequest,
    LoginResponse,
    MfaSetupResponse,
    StaffUserResponse,
    TotpCodeRequest,
)
from app.security.encryption import EncryptionError, get_encryptor
from app.security.mfa import build_provisioning_uri, generate_totp_secret, verify_totp_code
from app.security.passwords import hash_password, verify_password
from app.security.tokens import (
    TokenError,
    clear_auth_cookies,
    clear_mfa_challenge_cookie,
    create_access_token,
    create_mfa_challenge_token,
    create_refresh_token,
    decode_token,
    set_auth_cookies,
    set_mfa_challenge_cookie,
)

router = APIRouter(prefix="/auth", tags=["Authentication & Access"])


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


async def _issue_session_and_cookies(
    *,
    user: User,
    response: Response,
    db: AsyncSession,
    audit_action: str = "USER_LOGIN",
) -> StaffUserResponse:
    session_id = uuid.uuid4()
    refresh_jti = str(uuid.uuid4())
    refresh_token, refresh_expires_at = create_refresh_token(
        user_id=user.id,
        session_id=session_id,
        refresh_jti=refresh_jti,
    )
    access_token = create_access_token(
        user_id=user.id,
        role=user.role,
        session_id=session_id,
    )

    session_row = UserSession(
        id=session_id,
        user_id=user.id,
        refresh_jti=refresh_jti,
        revoked=False,
        expires_at=refresh_expires_at,
    )
    db.add(session_row)
    db.add(
        AuditEvent(
            actor_user_id=user.id,
            action=audit_action,
            entity_type="session",
            entity_id=str(session_id),
            metadata_json={"email": user.email, "role": user.role, "mfa_enabled": user.mfa_enabled},
        )
    )
    await db.commit()

    set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=refresh_token,
    )
    return StaffUserResponse.model_validate(user)


@router.post(
    "/bootstrap-admin",
    response_model=StaffUserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def bootstrap_admin(
    payload: BootstrapAdminRequest,
    db: AsyncSession = Depends(get_db),
) -> StaffUserResponse:
    if settings.BOOTSTRAP_TOKEN:
        if payload.bootstrap_token != settings.BOOTSTRAP_TOKEN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid bootstrap token.",
            )

    existing_admin_result = await db.execute(
        select(User.id).where(User.role == "ADMIN").limit(1)
    )
    if existing_admin_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An ADMIN account already exists. Bootstrap endpoint is locked.",
        )

    normalized_email = payload.email.strip().lower()
    existing_email_result = await db.execute(
        select(User.id).where(User.email == normalized_email).limit(1)
    )
    if existing_email_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        )

    try:
        password_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    encryptor = get_encryptor()
    encrypted_name = encryptor.encrypt_text(payload.full_name.strip())

    admin_user = User(
        email=normalized_email,
        full_name_enc=encrypted_name,
        role="ADMIN",
        password_hash=password_hash,
        mfa_enabled=False,
        is_active=True,
    )
    db.add(admin_user)
    await db.flush()

    audit_entry = AuditEvent(
        actor_user_id=admin_user.id,
        action="ADMIN_BOOTSTRAPPED",
        entity_type="user",
        entity_id=str(admin_user.id),
        metadata_json={"email": normalized_email, "role": "ADMIN"},
    )
    db.add(audit_entry)
    await db.commit()
    await db.refresh(admin_user)

    return StaffUserResponse.model_validate(admin_user)


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    normalized_email = payload.email.strip().lower()
    result = await db.execute(select(User).where(User.email == normalized_email))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive.",
        )

    if user.mfa_enabled:
        if not user.totp_secret_enc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="MFA is marked enabled but no TOTP secret is stored.",
            )
        challenge_token = create_mfa_challenge_token(user_id=user.id)
        set_mfa_challenge_cookie(response, challenge_token)
        return LoginResponse(
            message="MFA verification required.",
            mfa_required=True,
            user=None,
        )

    clear_mfa_challenge_cookie(response)
    authed_user = await _issue_session_and_cookies(
        user=user,
        response=response,
        db=db,
        audit_action="USER_LOGIN",
    )
    return LoginResponse(
        message="Authenticated successfully.",
        mfa_required=False,
        user=authed_user,
    )


@router.post("/mfa/setup", response_model=MfaSetupResponse)
async def setup_mfa(
    access_token_cookie: str | None = Cookie(default=None, alias=settings.ACCESS_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
) -> MfaSetupResponse:
    user, _ = await _get_authenticated_user(access_token_cookie, db)
    secret = generate_totp_secret()
    encryptor = get_encryptor()
    user.totp_secret_enc = encryptor.encrypt_text(secret)
    await db.commit()

    return MfaSetupResponse(
        secret=secret,
        provisioning_uri=build_provisioning_uri(email=user.email, secret=secret),
        message="Scan or enter this TOTP secret in your authenticator app, then call /auth/mfa/enable.",
    )


@router.post("/mfa/enable", response_model=StaffUserResponse)
async def enable_mfa(
    payload: TotpCodeRequest,
    access_token_cookie: str | None = Cookie(default=None, alias=settings.ACCESS_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
) -> StaffUserResponse:
    user, _ = await _get_authenticated_user(access_token_cookie, db)
    if not user.totp_secret_enc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Call /auth/mfa/setup first before enabling MFA.",
        )

    encryptor = get_encryptor()
    try:
        secret = encryptor.decrypt_text(user.totp_secret_enc)
    except EncryptionError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to decrypt stored TOTP secret.",
        ) from exc

    if not secret or not verify_totp_code(secret=secret, code=payload.code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired 6-digit MFA code.",
        )

    user.mfa_enabled = True
    db.add(
        AuditEvent(
            actor_user_id=user.id,
            action="MFA_ENABLED",
            entity_type="user",
            entity_id=str(user.id),
            metadata_json={"email": user.email},
        )
    )
    await db.commit()
    await db.refresh(user)
    return StaffUserResponse.model_validate(user)


@router.post("/mfa/verify", response_model=LoginResponse)
async def verify_login_mfa(
    payload: TotpCodeRequest,
    response: Response,
    mfa_challenge_cookie: str | None = Cookie(default=None, alias=settings.MFA_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    if not mfa_challenge_cookie:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing MFA challenge cookie. Please log in with email and password first.",
        )

    try:
        claims = decode_token(mfa_challenge_cookie, expected_type="mfa_challenge")
        user_id = uuid.UUID(claims["sub"])
    except (TokenError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="MFA challenge is invalid or expired.",
        ) from exc

    result = await db.execute(select(User).where(User.id == user_id, User.is_active.is_(True)))
    user = result.scalar_one_or_none()
    if user is None or not user.mfa_enabled or not user.totp_secret_enc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is not eligible for MFA verification.",
        )

    encryptor = get_encryptor()
    try:
        secret = encryptor.decrypt_text(user.totp_secret_enc)
    except EncryptionError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to decrypt stored TOTP secret.",
        ) from exc

    if not secret or not verify_totp_code(secret=secret, code=payload.code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid 6-digit TOTP code.",
        )

    clear_mfa_challenge_cookie(response)
    authed_user = await _issue_session_and_cookies(
        user=user,
        response=response,
        db=db,
        audit_action="USER_LOGIN_MFA",
    )
    return LoginResponse(
        message="MFA verified and session created.",
        mfa_required=False,
        user=authed_user,
    )


@router.post("/mfa/disable", response_model=StaffUserResponse)
async def disable_mfa(
    payload: DisableMfaRequest,
    access_token_cookie: str | None = Cookie(default=None, alias=settings.ACCESS_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
) -> StaffUserResponse:
    user, _ = await _get_authenticated_user(access_token_cookie, db)
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Password verification failed.",
        )
    if not user.totp_secret_enc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA is not configured on this account.",
        )

    encryptor = get_encryptor()
    try:
        secret = encryptor.decrypt_text(user.totp_secret_enc)
    except EncryptionError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to decrypt stored TOTP secret.",
        ) from exc

    if not secret or not verify_totp_code(secret=secret, code=payload.code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid 6-digit MFA code.",
        )

    user.mfa_enabled = False
    user.totp_secret_enc = None
    db.add(
        AuditEvent(
            actor_user_id=user.id,
            action="MFA_DISABLED",
            entity_type="user",
            entity_id=str(user.id),
            metadata_json={"email": user.email},
        )
    )
    await db.commit()
    await db.refresh(user)
    return StaffUserResponse.model_validate(user)


@router.post("/refresh", response_model=LoginResponse)
async def refresh_session(
    response: Response,
    refresh_token_cookie: str | None = Cookie(default=None, alias=settings.REFRESH_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    if not refresh_token_cookie:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token cookie.",
        )

    try:
        payload = decode_token(refresh_token_cookie, expected_type="refresh")
        user_id = uuid.UUID(payload["sub"])
        session_id = uuid.UUID(payload["sid"])
        token_jti = str(payload["jti"])
    except (TokenError, ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(User, UserSession)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            User.id == user_id,
            User.is_active.is_(True),
            UserSession.id == session_id,
            UserSession.refresh_jti == token_jti,
            UserSession.revoked.is_(False),
            UserSession.expires_at > now,
        )
    )
    row = result.first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session is invalid, expired, or already rotated.",
        )

    user, session_row = row[0], row[1]
    new_refresh_jti = str(uuid.uuid4())
    new_refresh_token, new_refresh_expires_at = create_refresh_token(
        user_id=user.id,
        session_id=session_row.id,
        refresh_jti=new_refresh_jti,
    )
    new_access_token = create_access_token(
        user_id=user.id,
        role=user.role,
        session_id=session_row.id,
    )

    session_row.refresh_jti = new_refresh_jti
    session_row.expires_at = new_refresh_expires_at
    await db.commit()

    set_auth_cookies(
        response,
        access_token=new_access_token,
        refresh_token=new_refresh_token,
    )
    return LoginResponse(
        message="Session refreshed.",
        mfa_required=False,
        user=StaffUserResponse.model_validate(user),
    )


@router.post("/logout")
async def logout(
    response: Response,
    access_token_cookie: str | None = Cookie(default=None, alias=settings.ACCESS_COOKIE_NAME),
    refresh_token_cookie: str | None = Cookie(default=None, alias=settings.REFRESH_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    session_uuid: uuid.UUID | None = None
    actor_uuid: uuid.UUID | None = None

    for raw_token, tok_type in (
        (access_token_cookie, "access"),
        (refresh_token_cookie, "refresh"),
    ):
        if raw_token:
            try:
                decoded = decode_token(raw_token, expected_type=tok_type)
                session_uuid = uuid.UUID(decoded["sid"])
                actor_uuid = uuid.UUID(decoded["sub"])
                break
            except (TokenError, ValueError):
                continue

    if session_uuid is not None:
        result = await db.execute(
            select(UserSession).where(UserSession.id == session_uuid)
        )
        session_row = result.scalar_one_or_none()
        if session_row is not None and not session_row.revoked:
            session_row.revoked = True
            db.add(
                AuditEvent(
                    actor_user_id=actor_uuid,
                    action="USER_LOGOUT",
                    entity_type="session",
                    entity_id=str(session_uuid),
                    metadata_json={"session_id": str(session_uuid)},
                )
            )
            await db.commit()

    clear_auth_cookies(response)
    clear_mfa_challenge_cookie(response)
    return {"message": "Logged out and session revoked."}


@router.get("/me", response_model=StaffUserResponse)
async def get_current_user_profile(
    access_token_cookie: str | None = Cookie(default=None, alias=settings.ACCESS_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
) -> StaffUserResponse:
    user, _ = await _get_authenticated_user(access_token_cookie, db)
    return StaffUserResponse.model_validate(user)

@router.post(
    "/users",
    response_model=StaffUserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_staff_user(
    payload: CreateStaffUserRequest,
    admin_user: User = Depends(require_roles("ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> StaffUserResponse:
    try:
        normalized_role = normalize_role(payload.role)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    normalized_email = payload.email.strip().lower()
    existing = await db.execute(select(User.id).where(User.email == normalized_email).limit(1))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        )

    try:
        password_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    encryptor = get_encryptor()
    new_user = User(
        email=normalized_email,
        full_name_enc=encryptor.encrypt_text(payload.full_name.strip()),
        role=normalized_role,
        password_hash=password_hash,
        mfa_enabled=False,
        is_active=True,
    )
    db.add(new_user)
    await db.flush()

    db.add(
        AuditEvent(
            actor_user_id=admin_user.id,
            action="STAFF_USER_CREATED",
            entity_type="user",
            entity_id=str(new_user.id),
            metadata_json={"email": normalized_email, "role": normalized_role},
        )
    )
    await db.commit()
    await db.refresh(new_user)
    return StaffUserResponse.model_validate(new_user)


@router.get("/users", response_model=list[StaffUserResponse])
async def list_staff_users(
    _: User = Depends(require_roles("ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> list[StaffUserResponse]:
    result = await db.execute(select(User).order_by(asc(User.created_at)))
    users = result.scalars().all()
    return [StaffUserResponse.model_validate(u) for u in users]