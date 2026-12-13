from pathlib import Path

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

    model_config = SettingsConfigDict(env_file=_ENV_FILE, env_file_encoding="utf-8", extra="ignore")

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
    gemini_api_key: str = ""  # get free key at aistudio.google.com (Gemini fallback)

    # App
    app_env: str = "development"
    log_level: str = "INFO"


# Single shared instance imported everywhere.
settings = Settings()
