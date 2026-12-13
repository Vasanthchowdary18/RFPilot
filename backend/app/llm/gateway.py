"""LLM Gateway — single entry point for all LLM calls.

Two LLM instances are provided:
  get_llm()        — query rewriting, short tasks (max 256 tokens)
  get_report_llm() — specialist extraction + report writing (max 1024 tokens)

Provider priority:
  1. Groq (llama-3.3-70b-versatile) — free tier, fast inference
  2. Gemini (gemini-1.5-flash) — fallback if groq_api_key is not set

Why two instances?
  Query rewriting only needs a short output. Using 256 tokens there saves
  Groq's 14,400 TPM free-tier budget for the more important report generation.
"""

from langchain_core.language_models.chat_models import BaseChatModel

from app.config import settings

_llm: BaseChatModel | None = None
_report_llm: BaseChatModel | None = None


def _make_groq(max_tokens: int) -> BaseChatModel:
    from langchain_groq import ChatGroq

    return ChatGroq(
        model="llama-3.3-70b-versatile",
        api_key=settings.groq_api_key,  # type: ignore[arg-type]
        temperature=0,
        max_tokens=max_tokens,
    )


def _make_gemini(max_tokens: int) -> BaseChatModel:
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model="gemini-1.5-flash",
        google_api_key=settings.gemini_api_key,
        temperature=0,
        max_output_tokens=max_tokens,
    )


def _make_llm(max_tokens: int) -> BaseChatModel:
    """Return Groq if key is set, otherwise fall back to Gemini."""
    if settings.groq_api_key:
        return _make_groq(max_tokens)
    if settings.gemini_api_key:
        return _make_gemini(max_tokens)
    # Neither key set — return Groq with empty key so the error is clear at call time.
    return _make_groq(max_tokens)


def get_llm() -> BaseChatModel:
    """Short-output LLM for query rewriting (max 256 tokens)."""
    global _llm
    if _llm is None:
        _llm = _make_llm(max_tokens=256)
    return _llm


def get_report_llm() -> BaseChatModel:
    """High-output LLM for specialist extraction and report writing (max 1024 tokens)."""
    global _report_llm
    if _report_llm is None:
        _report_llm = _make_llm(max_tokens=1024)
    return _report_llm
