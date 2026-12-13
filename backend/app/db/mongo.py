"""MongoDB connection lifecycle.

motor.AsyncIOMotorClient is a connection pool; we create one at startup and
reuse it for every request. The lifespan context manager in main.py calls
connect() and disconnect() so the pool is never open during tests unless
we explicitly initialise it.
"""

import certifi
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.config import settings

_client: AsyncIOMotorClient | None = None  # type: ignore[type-arg]


async def connect() -> None:
    global _client
    # Atlas (mongodb+srv://) requires TLS. On Windows, Python's bundled CA store
    # often lacks the root cert Atlas uses — certifi fixes TLSV1_ALERT_INTERNAL_ERROR.
    # Local docker MongoDB (mongodb://) has no TLS; passing tlsCAFile there would
    # auto-enable TLS and break the connection, so we only add it for Atlas URLs.
    if settings.mongodb_url.startswith("mongodb+srv://"):
        _client = AsyncIOMotorClient(settings.mongodb_url, tlsCAFile=certifi.where())
    else:
        _client = AsyncIOMotorClient(settings.mongodb_url)


async def disconnect() -> None:
    if _client is not None:
        _client.close()


def get_db() -> AsyncIOMotorDatabase:  # type: ignore[type-arg]
    if _client is None:
        raise RuntimeError("MongoDB client is not initialised. Call connect() first.")
    return _client[settings.mongodb_db_name]
