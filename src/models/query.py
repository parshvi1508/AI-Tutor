from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    document_id: UUID
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=10, ge=1, le=50)
    session_id: str | None = Field(default=None, max_length=64)
    learning_level: Literal["beginner", "intermediate", "advanced"] | None = None


class Citation(BaseModel):
    chunk_id: UUID
    page_numbers: list[int]
    relevant_text: str
    confidence: float = Field(ge=0.0, le=1.0)


class TokenUsage(BaseModel):
    prompt: int
    completion: int


class RetrievalScore(BaseModel):
    chunk_id: UUID
    rrf_score: float


class QueryResponse(BaseModel):
    answer: str
    explanation: list[str] = Field(default_factory=list)
    example: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    grounding_status: str = "supported"
    follow_up_question: str | None = None
    insufficient_evidence: bool = False
    tokens_used: TokenUsage = TokenUsage(prompt=0, completion=0)
    retrieval_scores: list[RetrievalScore] = Field(default_factory=list)


class GroundingResult(BaseModel):
    has_ungrounded_citations: bool
    valid_citations: list[Citation]
    invalid_citations: list[Citation]
