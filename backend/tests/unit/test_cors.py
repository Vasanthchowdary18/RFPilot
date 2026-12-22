import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.main import app


@pytest.mark.asyncio
async def test_library_delete_preflight_only_accepts_workspace_origin() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://api.test") as client:
        for origin, status in [(settings.web_origin.rstrip("/"), 200), ("https://other.test", 400)]:
            response = await client.options(
                "/api/v1/workspace/library/item",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "DELETE",
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            )
            assert response.status_code == status
            assert response.headers.get("access-control-allow-origin") == (
                origin if status == 200 else None
            )
