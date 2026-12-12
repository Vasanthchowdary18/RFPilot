"""GET /api/v1/health

Returns 200 if Mongo and Redis are reachable, 503 otherwise.
Used by docker compose healthchecks, Render health checks, and CI smoke tests.
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db.mongo import get_db
from app.db.redis import get_redis

router = APIRouter()


@router.get("/health")
async def health() -> JSONResponse:
    checks: dict[str, str] = {}
    ok = True

    # ── MongoDB ping ──────────────────────────────────────────────────────────
    try:
        await get_db().command("ping")
        checks["mongo"] = "ok"
    except Exception as exc:
        checks["mongo"] = f"error: {exc}"
        ok = False

    # ── Redis ping ────────────────────────────────────────────────────────────
    try:
        await get_redis().ping()
        checks["redis"] = "ok"
    except Exception as exc:
        checks["redis"] = f"error: {exc}"
        ok = False

    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ok" if ok else "degraded", "checks": checks},
    )
