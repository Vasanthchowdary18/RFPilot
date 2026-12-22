"""Integration tests for auth endpoints.

Covers:
- signup creates a user and returns tokens
- login with correct credentials returns tokens
- login with wrong password returns 401
- protected route with valid access token returns 200
- protected route with no token returns 401
- protected route with expired/invalid token returns 401
- refresh rotates tokens
"""

import pytest
from httpx import AsyncClient

SIGNUP_PAYLOAD = {
    "email": "test@example.com",
    "password": "securepass1",
    "full_name": "Test User",
}


@pytest.mark.asyncio
async def test_signup_returns_tokens(client: AsyncClient) -> None:
    response = await client.post("/api/v1/auth/signup", json=SIGNUP_PAYLOAD)
    assert response.status_code == 201
    body = response.json()
    assert "access_token" in body
    assert "refresh_token" in body
    assert body["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_signup_duplicate_email_returns_409(client: AsyncClient) -> None:
    # First signup succeeds (may already exist from previous test).
    await client.post("/api/v1/auth/signup", json=SIGNUP_PAYLOAD)
    # Second signup with same email must conflict.
    response = await client.post("/api/v1/auth/signup", json=SIGNUP_PAYLOAD)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


@pytest.mark.asyncio
async def test_login_correct_credentials(client: AsyncClient) -> None:
    await client.post("/api/v1/auth/signup", json=SIGNUP_PAYLOAD)
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": SIGNUP_PAYLOAD["email"], "password": SIGNUP_PAYLOAD["password"]},
    )
    assert response.status_code == 200
    assert "access_token" in response.json()


@pytest.mark.asyncio
async def test_login_wrong_password_returns_401(client: AsyncClient) -> None:
    await client.post("/api/v1/auth/signup", json=SIGNUP_PAYLOAD)
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": SIGNUP_PAYLOAD["email"], "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_protected_route_with_valid_token(client: AsyncClient) -> None:
    signup = await client.post(
        "/api/v1/auth/signup",
        json={
            "email": "protected@example.com",
            "password": "securepass1",
            "full_name": "Protected User",
        },
    )
    access_token = signup.json()["access_token"]

    response = await client.put(
        "/api/v1/me/company-profile",
        json={"headcount": 50, "tech_skills": ["Python"]},
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_protected_route_missing_token_returns_401(client: AsyncClient) -> None:
    response = await client.put("/api/v1/me/company-profile", json={})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_protected_route_invalid_token_returns_401(client: AsyncClient) -> None:
    response = await client.put(
        "/api/v1/me/company-profile",
        json={},
        headers={"Authorization": "Bearer this.is.not.valid"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_returns_new_tokens(client: AsyncClient) -> None:
    signup = await client.post(
        "/api/v1/auth/signup",
        json={
            "email": "refresh@example.com",
            "password": "securepass1",
            "full_name": "Refresh User",
        },
    )
    refresh_token = signup.json()["refresh_token"]

    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert response.status_code == 200
    body = response.json()
    assert "access_token" in body
    assert "refresh_token" in body
    # Tokens must be rotated (different from the originals).
    assert body["refresh_token"] != refresh_token


@pytest.mark.asyncio
async def test_refresh_with_invalid_token_returns_401(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": "not.a.real.token"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_returning_login_and_independent_sessions(client: AsyncClient) -> None:
    url = "/api/v1/auth/"
    details = {**SIGNUP_PAYLOAD, "email": "Returning.User@example.com"}
    first = await client.post(url + "signup", json=details)
    assert first.status_code == 201
    details["email"] = " returning.user@EXAMPLE.COM "
    assert (await client.post(url + "signup", json=details)).status_code == 409
    second = await client.post(url + "login", json=details)
    assert second.status_code == 200
    for session in (first, second):
        body = {"refresh_token": session.json()["refresh_token"]}
        assert (await client.post(url + "refresh", json=body)).status_code == 200
        assert (await client.post(url + "refresh", json=body)).status_code == 401
