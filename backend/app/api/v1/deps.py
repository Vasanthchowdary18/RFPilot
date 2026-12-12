"""FastAPI dependencies shared across routers.

get_current_user is the standard auth guard: attach it to any route that
requires a logged-in user via `Depends(get_current_user)`.
"""

from typing import Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError

from app.core.errors import UnauthorizedError
from app.core.security import decode_token
from app.db.mongo import get_db
from app.db.repositories.user_repo import UserRepository

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict[str, Any]:
    """Decode the Bearer JWT and return the user document from Mongo.

    Raises UnauthorizedError (→ 401) if the token is missing, malformed,
    expired, or the user no longer exists.
    """
    if credentials is None:
        raise UnauthorizedError("Missing Bearer token.")

    try:
        payload = decode_token(credentials.credentials)
    except JWTError as exc:
        raise UnauthorizedError("Invalid or expired token.") from exc

    if payload.get("type") != "access":
        raise UnauthorizedError("Expected an access token.")

    user_id: str = str(payload["sub"])
    repo = UserRepository(get_db())
    user = await repo.find_by_id(user_id)

    if user is None:
        raise UnauthorizedError("User not found.")

    return user
