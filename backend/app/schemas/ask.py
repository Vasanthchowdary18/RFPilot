"""Request/response schemas for the /ask endpoint."""

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    doc_id: str = Field(..., description="The document to query against.")
    question: str = Field(..., min_length=5, max_length=500)


class ChunkResult(BaseModel):
    chunk_id: str
    text: str
    section_heading: str
    page_start: int
    page_end: int
    rerank_score: float


class AskResponse(BaseModel):
    doc_id: str
    question: str
    rewritten_query: str
    chunks: list[ChunkResult]
