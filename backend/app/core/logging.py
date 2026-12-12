"""Structured JSON logging using structlog.

Every log line is a JSON object. A request_id is injected per-request via a
FastAPI middleware and stored in a contextvars.ContextVar so it flows through
async calls automatically — no thread-local hacks needed.
"""

import contextvars
import logging
import uuid
from typing import Any

import structlog

# ContextVar holds the request ID for the current async task.
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default="no-request"
)


def add_request_id(
    logger: logging.Logger,  # noqa: ARG001
    method: str,  # noqa: ARG001
    event_dict: structlog.types.EventDict,
) -> structlog.types.EventDict:
    """structlog processor: inject the current request_id into every log line."""
    event_dict["request_id"] = request_id_var.get()
    return event_dict


def configure_logging(log_level: str = "INFO") -> None:
    """Call once at startup to configure structlog for JSON output."""
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            add_request_id,
            structlog.stdlib.add_log_level,
            # add_logger_name requires a stdlib Logger; we use PrintLoggerFactory
            # so we skip it and bind the name manually via get_logger(name).
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelName(log_level.upper())
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def new_request_id() -> str:
    return str(uuid.uuid4())


def get_logger(name: str = __name__) -> Any:
    """Return a structlog bound logger.  Typed as Any to avoid structlog stub issues."""
    return structlog.get_logger(name)
