from unittest.mock import patch

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.llm import gateway


@pytest.mark.asyncio
async def test_same_provider_fallback() -> None:
    def unavailable(prompt: str) -> AIMessage:
        raise RuntimeError("Model unavailable")

    primary = RunnableLambda(unavailable)
    backup = RunnableLambda(lambda prompt: AIMessage(content="recovered"))
    with (
        patch.object(gateway.settings, "gemini_api_key", "dummy"),
        patch.object(gateway.settings, "gemini_model", "primary"),
        patch.object(gateway.settings, "gemini_backup_model", "backup"),
        patch.object(gateway.settings, "groq_api_key", "dummy"),
        patch.object(gateway.settings, "allow_groq_fallback", False),
        patch.object(gateway, "_make_gemini", side_effect=[primary, backup]),
        patch.object(gateway, "_make_groq") as groq,
    ):
        response = await gateway._make_llm(256).ainvoke("test")
        assert response.content == "recovered"
        groq.assert_not_called()
