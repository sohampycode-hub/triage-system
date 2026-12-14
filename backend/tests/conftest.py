import uuid
from collections.abc import AsyncIterator

import pytest_asyncio
from fastapi import HTTPException, status
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal, engine
from app.main import app
from app.models.user import User
from app.security import rbac as rbac_module
from app.security.encryption import get_encryptor


async def get_or_create_test_user(role: str) -> User:
    email = f"{role.lower()}@test.local"
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(User).where(User.email == email))
        existing = res.scalar_one_or_none()
        if existing is not None:
            return existing

        user = User(
            id=uuid.uuid4(),
            email=email,
            full_name_enc=get_encryptor().encrypt_text(f"Test {role}"),
            role=role,
            password_hash="!test-non-login-placeholder",
            mfa_enabled=False,
            is_active=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app.dependency_overrides.clear()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()
    await engine.dispose()


async def act_as_role(allowed_roles: tuple[str, ...], active_role: str) -> None:
    test_user = await get_or_create_test_user(active_role)

    async def _guard_override() -> User:
        if active_role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{active_role}' is not permitted for this action.",
            )
        return test_user

    for route in app.routes:
        dependant = getattr(route, "dependant", None)
        if not dependant:
            continue
        for sub in dependant.dependencies:
            call = sub.call
            if call is None:
                continue
            qualname = getattr(call, "__qualname__", "")
            module_name = getattr(call, "__module__", "")
            if module_name == rbac_module.__name__ and "require_roles" in qualname:
                app.dependency_overrides[call] = _guard_override

    for attr_name in ("get_current_user", "get_current_active_user"):
        current_dep = getattr(rbac_module, attr_name, None)
        if callable(current_dep):
            app.dependency_overrides[current_dep] = _guard_override