"""LLM Gateway — single entry point for all LLM calls.

All LLM usage in RFPilot goes through this module so that:
  - Groq is the primary provider (free tier, fast inference).
  - The model name is configured once; swapping providers means one edit.
  - Callers never import langchain_groq directly — easier to add fallbacks later.

Why Groq?
  Groq's free tier gives ~14,400 tokens/min on llama-3.3-70b-versatile, which
  is enough for query rewriting and report generation without a credit card.
"""

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_groq import ChatGroq

from app.config import settings

# Lazy singleton — created on first call, reused after.
_llm: BaseChatModel | None = None


def get_llm() -> BaseChatModel:
    """Return the shared LLM instance (Groq, llama-3.3-70b-versatile)."""
    global _llm
    if _llm is None:
        _llm = ChatGroq(
            model="llama-3.3-70b-versatile",
            api_key=settings.groq_api_key,  # type: ignore[arg-type]
            temperature=0,  # deterministic — we want consistent rewrites
            max_tokens=256,  # query rewrites are short; cap to save tokens
        )
    return _llm
