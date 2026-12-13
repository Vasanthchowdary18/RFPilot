"""Unit tests for query rewriter — mocks the LLM to avoid API calls."""

from unittest.mock import AsyncMock, patch

import pytest

from app.retrieval.query_rewriter import rewrite_query


@pytest.mark.asyncio
async def test_rewrite_returns_llm_output() -> None:
    mock_response = AsyncMock()
    mock_response.content = "IT vendor certification requirements ISO 27001"

    with patch("app.retrieval.query_rewriter.get_llm") as mock_get_llm:
        mock_llm = AsyncMock()
        mock_llm.ainvoke = AsyncMock(return_value=mock_response)
        mock_get_llm.return_value = mock_llm

        result = await rewrite_query("what certs do we need?")

    assert result == "IT vendor certification requirements ISO 27001"


@pytest.mark.asyncio
async def test_rewrite_falls_back_on_error() -> None:
    with patch("app.retrieval.query_rewriter.get_llm") as mock_get_llm:
        mock_llm = AsyncMock()
        mock_llm.ainvoke = AsyncMock(side_effect=Exception("API error"))
        mock_get_llm.return_value = mock_llm

        result = await rewrite_query("original question")

    assert result == "original question"


@pytest.mark.asyncio
async def test_rewrite_falls_back_on_empty_response() -> None:
    mock_response = AsyncMock()
    mock_response.content = "   "  # empty after strip

    with patch("app.retrieval.query_rewriter.get_llm") as mock_get_llm:
        mock_llm = AsyncMock()
        mock_llm.ainvoke = AsyncMock(return_value=mock_response)
        mock_get_llm.return_value = mock_llm

        result = await rewrite_query("original question")

    assert result == "original question"
