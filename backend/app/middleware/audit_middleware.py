import uuid
from datetime import datetime, timezone

import jwt
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.audit import AuditEvent

MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _extract_actor_id(request: Request) -> uuid.UUID | None:
    raw_token = request.cookies.get(settings.ACCESS_COOKIE_NAME)
    if not raw_token:
        return None
    try:
        payload = jwt.decode(
            raw_token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        if payload.get("type") != "access" or not payload.get("sub"):
            return None
        return uuid.UUID(payload["sub"])
    except Exception:
        return None


class AuditTrailMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)

        path = request.url.path
        if not path.startswith(settings.API_V1_PREFIX):
            return response

        should_log = (request.method.upper() in MUTATING_METHODS) or (
            response.status_code in (401, 403)
        )
        if not should_log:
            return response

        actor_id = _extract_actor_id(request)
        action = (
            "ACCESS_DENIED"
            if response.status_code == 403
            else "UNAUTHORIZED_ATTEMPT"
            if response.status_code == 401
            else f"HTTP_{request.method.upper()}"
        )

        try:
            async with AsyncSessionLocal() as session:
                session.add(
                    AuditEvent(
                        actor_user_id=actor_id,
                        action=action,
                        entity_type="http_request",
                        entity_id=path[:128],
                        metadata_json={
                            "method": request.method.upper(),
                            "path": path,
                            "status_code": response.status_code,
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        },
                    )
                )
                await session.commit()
        except Exception:
            pass

        return response