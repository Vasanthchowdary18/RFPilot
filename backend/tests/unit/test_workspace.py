import json
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from app.api.v1.workspace import evaluate
from app.llm import monitor


def test_scoring_requires_evidence_and_respects_mandatory_gaps() -> None:
    raw = json.dumps(
        {
            "findings": [
                {
                    "area": area,
                    "rating": "Supported",
                    "reason": "Test",
                    "action": "Check",
                    "evidence": "Verified staff",
                }
                for area in ("Eligibility", "Technical", "Schedule", "Risk")
            ]
        }
    )
    assert evaluate(raw, {}, [])["score"] == 0
    report = {"checks": [{"mandatory": True, "result": "Gap", "note": ""}]}
    assert evaluate(raw, report, [{"text": "Verified staff"}])["decision"].startswith("No bid")


@pytest.mark.asyncio
async def test_export_sends_only_metrics(monkeypatch: Any) -> None:
    monkeypatch.setattr(monitor.settings, "langfuse_base_url", "http://localhost:3000")
    post = AsyncMock(
        return_value=monitor.httpx.Response(
            200, request=monitor.httpx.Request("POST", "https://example.org")
        )
    )
    with patch.object(monitor.httpx.AsyncClient, "post", post):
        await monitor.export(
            {
                "agent": "critic",
                "model": "test",
                "input": 5,
                "output": 10,
                "usd": 0.01,
                "ok": True,
                "private": "secret text",
            },
            10,
            20,
        )
    assert "secret text" not in str(post.call_args)
    assert "usage_details" in str(post.call_args)
