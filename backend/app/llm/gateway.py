"""LLM Gateway — single entry point for all LLM calls.

Two LLM instances are provided:
  get_llm()        — query rewriting, short tasks (max 256 tokens)
  get_report_llm() — specialist extraction + report writing (max 1024 tokens)

Provider priority (Gemini first — higher free-tier RPM):
  1. Gemini  configured by GEMINI_MODEL
  2. Groq    llama-3.3-70b-versatile — 30 RPM, 14 400 TPM free

Why two instances?
  Query rewriting only needs a short output. Using 256 tokens there saves
  Groq's 14,400 TPM free-tier budget for the more important report generation.
"""

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.runnables import Runnable

from app.config import settings

Model = Runnable[Any, BaseMessage]

_llm: Model | None = None
_report_llm: Model | None = None


def _make_groq(max_tokens: int) -> BaseChatModel:
    from langchain_groq import ChatGroq

    return ChatGroq(
        # llama-3.3-70b-versatile: best Groq free-tier model for structured extraction
        model="llama-3.3-70b-versatile",
        # Free tier is 14 400 TPM; parallel specialists can burst past it.
        # The SDK honours the retry-after header, so more retries = wait, not fail.
        max_retries=8,
        api_key=settings.groq_api_key,  # type: ignore[arg-type]
        temperature=0,
        max_tokens=max_tokens,
    )


def _make_gemini(max_tokens: int, model: str) -> BaseChatModel:
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=model,
        max_retries=1,
        google_api_key=settings.gemini_api_key,
        max_output_tokens=max_tokens,
    )


def _make_llm(max_tokens: int) -> Model:
    """Return Gemini if key is set, otherwise fall back to Groq."""
    if settings.gemini_api_key:
        primary = _make_gemini(max_tokens, settings.gemini_model)
        backups = []
        if settings.gemini_backup_model and settings.gemini_backup_model != settings.gemini_model:
            backups.append(_make_gemini(max_tokens, settings.gemini_backup_model))
        if settings.allow_groq_fallback and settings.groq_api_key:
            backups.append(_make_groq(max_tokens))
        return primary.with_fallbacks(backups) if backups else primary
    if settings.groq_api_key:
        return _make_groq(max_tokens)
    # Neither key set — return Groq with empty key so the error is clear at call time.
    return _make_groq(max_tokens)


def get_llm() -> Model:
    """Short-output LLM for query rewriting (max 256 tokens)."""
    global _llm
    if _llm is None:
        _llm = _make_llm(max_tokens=256)
    return _llm


def get_report_llm() -> Model:
    """High-output LLM for specialist extraction and report writing (max 2048 tokens)."""
    global _report_llm
    if _report_llm is None:
        _report_llm = _make_llm(max_tokens=2048)
    return _report_llm


def reset_llm_singletons() -> None:
    """Reset cached LLM instances — called in tests to swap providers."""
    global _llm, _report_llm
    _llm = None
    _report_llm = None
