from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Walk up from this file (app/config.py) to find the .env in the repo root.
# This works regardless of which directory uvicorn / pytest is launched from.
_HERE = Path(__file__).resolve().parent  # backend/app/
_ENV_PATHS = [
    _HERE.parent / ".env",  # backend/.env
    _HERE.parent.parent / ".env",  # repo root .env
]
_ENV_FILE = next((str(p) for p in _ENV_PATHS if p.exists()), ".env")


class Settings(BaseSettings):
    """All configuration is read from environment variables (or .env file).

    pydantic-settings automatically coerces types, so ACCESS_TOKEN_EXPIRE_MINUTES="15"
    in .env becomes an int here without any extra work.
    """

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE, env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )

    # MongoDB
    mongodb_url: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "rfpilot"

    # Redis
    redis_url: str = "redis://localhost:6379"

    # JWT
    jwt_secret_key: str = "change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # LLM — Week 3+
    groq_api_key: str = ""  # get free key at console.groq.com
    langfuse_base_url: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    model_rates: dict[str, list[float]] = {}
    embedded_worker: bool = True
    enable_reranker: bool = True
    gemini_backup_model: str = "gemini-flash-lite-latest"
    allow_groq_fallback: bool = False
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_api_key: str = ""  # get free key at aistudio.google.com (Gemini fallback)

    # App
    web_origin: str = "http://localhost:5173"
    app_env: str = "development"
    log_level: str = "INFO"
    ai_calls_per_day: int = Field(default=100, ge=1)
    uploads_per_day: int = Field(default=10, ge=1)
    storage_limit_mb: int = Field(default=100, ge=1)

    @property
    def production(self) -> bool:
        return self.app_env.strip().lower() in {"prod", "production"}

    def model_post_init(self, __context: object) -> None:
        if not self.production:
            return
        if len(self.jwt_secret_key.strip()) < 32 or self.jwt_secret_key.startswith("change-me"):
            raise ValueError("Set JWT_SECRET_KEY to a random secret of at least 32 characters.")
        origin = urlsplit(self.web_origin)
        if (
            origin.scheme != "https"
            or not origin.hostname
            or "*" in self.web_origin
            or origin.username is not None
            or origin.path not in ("", "/")
            or origin.query
            or origin.fragment
        ):
            raise ValueError("WEB_ORIGIN must be a single HTTPS origin.")
        if not (self.gemini_api_key.strip() or self.groq_api_key.strip()):
            raise ValueError("Configure a model provider before production startup.")


# Single shared instance imported everywhere.
settings = Settings()
