"""Record model metrics without storing prompts, answers or tender excerpts."""

import json
import logging
import secrets
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.config import settings
from app.core.rate_limit import limit_model_call
from app.db.mongo import get_db


def configured() -> bool:
    return bool(
        settings.langfuse_base_url and settings.langfuse_public_key and settings.langfuse_secret_key
    )


async def export(event: dict[str, Any], start: int, end: int) -> None:
    base = settings.langfuse_base_url.rstrip("/")
    url = urlsplit(base)
    if url.scheme != "https" and url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Use HTTPS for remote telemetry")
    attributes = {
        "langfuse.observation.type": "generation",
        "langfuse.observation.model.name": event["model"],
        "gen_ai.request.model": event["model"],
        "langfuse.observation.usage_details": json.dumps(
            {"input": event["input"], "output": event["output"]}
        ),
    }
    if event["usd"] is not None:
        attributes["langfuse.observation.cost_details"] = json.dumps({"total": event["usd"]})
    span = {
        "traceId": secrets.token_hex(16),
        "spanId": secrets.token_hex(8),
        "name": event["agent"],
        "kind": 3,
        "startTimeUnixNano": str(start),
        "endTimeUnixNano": str(end),
        "status": {"code": 1 if event["ok"] else 2},
        "attributes": [{"key": k, "value": {"stringValue": str(v)}} for k, v in attributes.items()],
    }
    payload = {"resourceSpans": [{"scopeSpans": [{"scope": {"name": "rfpilot"}, "spans": [span]}]}]}
    async with httpx.AsyncClient(timeout=2) as client:
        response = await client.post(
            base + "/api/public/otel/v1/traces",
            json=payload,
            auth=(settings.langfuse_public_key, settings.langfuse_secret_key),
        )
        response.raise_for_status()


async def invoke(llm: Any, messages: Any, uid: str, agent: str) -> Any:
    await limit_model_call()
    start = time.time_ns()
    result = None
    try:
        result = await llm.ainvoke(messages)
        return result
    finally:
        try:
            end = time.time_ns()
            metadata = getattr(result, "response_metadata", {}) or {}
            usage = getattr(result, "usage_metadata", {}) or {}
            model = str(
                metadata.get("model_name") or metadata.get("model") or "unknown"
            ).removeprefix("models/")
            inp, out = int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
            rates = settings.model_rates.get(model)
            usd = (
                (inp * rates[0] + out * rates[1]) / 1e6
                if rates and len(rates) == 2 and usage
                else None
            )
            event = {
                "agent": agent,
                "model": model,
                "ms": (end - start) // 1000000,
                "input": inp,
                "output": out,
                "usd": usd,
                "ok": result is not None,
                "at": datetime.now(timezone.utc),
                "export": "off",
            }
            if configured():
                try:
                    await export(event, start, end)
                    event["export"] = "sent"
                except Exception:
                    event["export"] = "failed"
            if uid:
                await get_db()["model_events"].insert_one({**event, "user_id": uid})
        except Exception:
            logging.getLogger(__name__).warning("Could not record model metrics")
