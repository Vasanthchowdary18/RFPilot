"""Query rewriter — improves retrieval by rewriting the user's question.

Why rewrite queries?
  Users ask questions in natural language: "what certs do we need?".
  A vector search on that exact string may miss chunks that say "ISO 27001
  certification is mandatory". The rewriter expands the question into a more
  search-friendly form that matches how RFP documents are written.

The rewriter returns a single rewritten query string. It runs async via
LangChain's ainvoke so it doesn't block the event loop.

If the LLM call fails (rate limit, no API key), we fall back to the original
question — retrieval still works, just less precisely.
"""

import logging

from langchain_core.messages import HumanMessage, SystemMessage

from app.llm.gateway import get_llm

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
You are a search query optimizer for RFP (Request for Proposal) documents.
Given a user question, rewrite it into a concise search query (max 30 words)
that will retrieve the most relevant passages from an RFP document.

Rules:
- Expand abbreviations (e.g. "certs" → "certifications", "SLA" → "service level agreement")
- Keep domain-specific terms exact (ISO numbers, regulation names)
- Remove conversational filler ("can you tell me", "I want to know")
- Output ONLY the rewritten query, no explanation
"""


async def rewrite_query(question: str) -> str:
    """Rewrite a user question into a retrieval-optimized search query.

    Falls back to the original question if the LLM call fails.
    """
    from app.config import settings

    if settings.app_env == "evaluation":
        return question
    try:
        llm = get_llm()
        messages = [
            SystemMessage(content=_SYSTEM_PROMPT),
            HumanMessage(content=question),
        ]
        from app.core.rate_limit import limit_model_call

        await limit_model_call()
        response = await llm.ainvoke(messages)
        rewritten = (
            response.text if isinstance(response.content, list) else response.content
        ).strip()
        if rewritten:
            return rewritten
    except Exception:
        logger.warning("Query rewrite failed, using original question", exc_info=True)
    return question
