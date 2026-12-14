import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_invalid_login_credentials_rejected(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "nonexistent@hospital.org", "password": "wrong-password"},
    )
    assert resp.status_code in (400, 401)


@pytest.mark.asyncio
async def test_mfa_verify_without_challenge_cookie_rejected(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/mfa/verify",
        json={"code": "123456", "totp_code": "123456"},
    )
    assert resp.status_code in (400, 401)


@pytest.mark.asyncio
async def test_logout_endpoint_succeeds(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/auth/logout")
    assert resp.status_code == 200