"""Single error shape for the whole API.

Every error response looks like:
    {"error": {"code": "...", "message": "...", "retry_after": null}}

Raising AppError anywhere in the codebase (or in a dependency) will produce
this shape automatically via the registered exception handler in main.py.
"""

from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Base application error.  Raise this instead of HTTPException."""

    def __init__(
        self, code: str, message: str, status_code: int = 400, retry_after: int | None = None
    ):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retry_after = retry_after
        super().__init__(message)


def _error_body(code: str, message: str, retry_after: int | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "retry_after": retry_after}}


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:  # noqa: ARG001
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_body(exc.code, exc.message, exc.retry_after),
    )


# ── Convenience subclasses ────────────────────────────────────────────────────


class NotFoundError(AppError):
    def __init__(self, resource: str) -> None:
        super().__init__("NOT_FOUND", f"{resource} not found.", status_code=404)


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Authentication required.") -> None:
        super().__init__("UNAUTHORIZED", message, status_code=401)


class ForbiddenError(AppError):
    def __init__(self, message: str = "Access denied.") -> None:
        super().__init__("FORBIDDEN", message, status_code=403)


class ConflictError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__("CONFLICT", message, status_code=409)


class ValidationError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__("VALIDATION_ERROR", message, status_code=422)
