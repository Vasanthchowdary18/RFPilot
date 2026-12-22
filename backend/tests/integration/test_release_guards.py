from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.config import Settings, settings
from app.core.errors import AppError
from app.core.rate_limit import LOGIN_LIMITER, SIGNUP_LIMITER, limit_model_call


@pytest.mark.parametrize(
    "field,value",
    [
        ("jwt_secret_key", "change-me"),
        ("web_origin", "http://example.org"),
        ("web_origin", "https://*.example.org"),
        ("gemini_api_key", ""),
    ],
)
def test_production_settings(field: str, value: str) -> None:
    config = dict(
        app_env="production",
        jwt_secret_key="a" * 40,
        web_origin="https://example.org",
        gemini_api_key="fixture",
        groq_api_key="",
    )
    assert Settings(**config).production
    with pytest.raises(ValidationError):
        Settings(**{**config, field: value})


@pytest.mark.asyncio
async def test_redacted_health(client: AsyncClient) -> None:
    db = AsyncMock()
    db.command.side_effect = RuntimeError("private-db-address")
    with patch("app.api.v1.health.get_db", return_value=db):
        result = await client.get("/api/v1/health")
    assert result.status_code == 503
    assert "private-db-address" not in result.text


@pytest.mark.asyncio
async def test_global_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "ai_calls_per_day", 1)
    await limit_model_call()
    with pytest.raises(AppError) as error:
        await limit_model_call()
    assert error.value.status_code == 429


@pytest.mark.asyncio
async def test_upload_limits(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "uploads_per_day", 2)
    monkeypatch.setattr(settings, "storage_limit_mb", 1)
    signup = await client.post(
        "/api/v1/auth/signup",
        json={
            "email": "limits@example.com",
            "full_name": "Example User",
            "password": "Example123!",
        },
    )
    headers = {"Authorization": "Bearer " + signup.json()["access_token"]}
    for size, status in [(600000, 202), (600000, 413), (50, 429)]:
        response = await client.post(
            "/api/v1/documents",
            headers=headers,
            files={"file": ("stub.pdf", b"%PDF-1.4 " + b"x" * size, "application/pdf")},
        )
        assert response.status_code == status, response.text


@pytest.mark.asyncio
async def test_auth_limits(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "email": "visitor@example.com",
        "password": "Example123!",
        "full_name": "Example User",
    }
    for endpoint, limiter, expected in [
        ("signup", SIGNUP_LIMITER, 201),
        ("login", LOGIN_LIMITER, 200),
    ]:
        monkeypatch.setattr(limiter, "max_calls", 1)
        for code in (expected, 429):
            response = await client.post("/api/v1/auth/" + endpoint, json=payload)
            assert response.status_code == code
