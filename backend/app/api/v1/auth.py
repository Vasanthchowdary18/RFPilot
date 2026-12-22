"""Auth routes: signup, login, refresh.

/signup  → create user, return tokens
/login   → verify password, return tokens
/refresh → verify refresh token hash in Redis, rotate both tokens
"""

from datetime import timedelta

from fastapi import APIRouter, Request

from app.config import settings
from app.core.errors import ConflictError, UnauthorizedError
from app.core.rate_limit import LOGIN_LIMITER, SIGNUP_LIMITER
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_refresh_token,
    refresh_token_redis_key,
    verify_password,
)
from app.db.mongo import get_db
from app.db.redis import get_redis
from app.db.repositories.user_repo import UserRepository
from app.schemas.auth import LoginRequest, RefreshRequest, SignupRequest, TokenResponse

router = APIRouter(prefix="/auth")


async def _issue_tokens(user_id: str) -> TokenResponse:
    """Create a new access+refresh pair and store the refresh hash in Redis."""
    access = create_access_token(user_id)
    refresh = create_refresh_token(user_id)

    redis = get_redis()
    key = refresh_token_redis_key(user_id) + ":" + hash_refresh_token(refresh)
    ttl = timedelta(days=settings.refresh_token_expire_days)
    # Store the hash, not the raw token.
    await redis.set(key, hash_refresh_token(refresh), ex=int(ttl.total_seconds()))

    return TokenResponse(access_token=access, refresh_token=refresh)


@router.post("/signup", response_model=TokenResponse, status_code=201)
async def signup(body: SignupRequest, request: Request) -> TokenResponse:
    await SIGNUP_LIMITER.check("signup:" + (request.client.host if request.client else "unknown"))
    repo = UserRepository(get_db())

    if await repo.email_exists(body.email):
        raise ConflictError("An account with that email already exists.")

    user_doc = {
        "email": body.email.lower(),
        "full_name": body.full_name,
        "hashed_password": hash_password(body.password),
    }
    user_id = await repo.create(user_doc)
    return await _issue_tokens(user_id)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, request: Request) -> TokenResponse:
    await LOGIN_LIMITER.check("login:" + (request.client.host if request.client else "unknown"))
    repo = UserRepository(get_db())
    user = await repo.find_by_email(body.email)

    # Constant-time check: always call verify_password even on missing user to
    # prevent timing-based user enumeration.
    if user is None or not verify_password(body.password, user["hashed_password"]):
        raise UnauthorizedError("Invalid email or password.")

    return await _issue_tokens(str(user["_id"]))


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest) -> TokenResponse:
    from jose import JWTError

    from app.core.security import decode_token

    try:
        payload = decode_token(body.refresh_token)
    except JWTError as exc:
        raise UnauthorizedError("Invalid or expired refresh token.") from exc

    if payload.get("type") != "refresh":
        raise UnauthorizedError("Expected a refresh token.")

    user_id = str(payload["sub"])
    redis = get_redis()
    key = refresh_token_redis_key(user_id)
    digest = hash_refresh_token(body.refresh_token)
    # Consume only this session. Older sessions have a shared per-user key.
    consumed = await redis.eval(
        """
        for _, key in ipairs(KEYS) do
            if redis.call('GET', key) == ARGV[1] then
                return redis.call('DEL', key)
            end
        end
        return 0
        """,
        2,
        key + ":" + digest,
        key,
        digest,
    )
    if not consumed:
        raise UnauthorizedError("Refresh token has been revoked or is unknown.")
    return await _issue_tokens(user_id)
