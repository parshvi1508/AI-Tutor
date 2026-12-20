from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

TutorMode = Literal["answer", "quiz", "summary", "step_by_step"]


class QueryRequest(BaseModel):
    document_id: UUID
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=10, ge=1, le=50)
    session_id: str | None = Field(default=None, max_length=64)
    learning_level: Literal["beginner", "intermediate", "advanced"] | None = None
    mode: TutorMode | None = None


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
    semantic_score: float | None = None
    keyword_score: float | None = None
    cross_encoder_score: float | None = None


class Evidence(BaseModel):
    chunk_id: UUID
    content: str
    source_pages: list[int]
    chapter: str | None = None
    parent_heading: str | None
    low_ocr_pages: list[int]


class QueryResponse(BaseModel):
    mode: TutorMode = "answer"
    evidence: list[Evidence] = Field(default_factory=list)
    invalid_pages: list[int] = Field(default_factory=list)
    summary: str | None = None
    key_points: list[str] = Field(default_factory=list)
    topic: str | None = None
    prerequisites: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    answer: str
    explanation: list[str] = Field(default_factory=list)
    example: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    grounding_status: str = "supported"
    follow_up_question: str | None = None
    insufficient_evidence: bool = False
    tokens_used: TokenUsage = TokenUsage(prompt=0, completion=0)
    retrieval_scores: list[RetrievalScore] = Field(default_factory=list)
    retrieval_strategy: str = "hybrid"
    ocr_confidence_warnings: list[str] = Field(default_factory=list)
    claim_verifications: list[ClaimVerification] = Field(default_factory=list)
    quiz_questions: list[QuizQuestion] | None = None

    @classmethod
    def no_evidence(cls, mode: TutorMode | None) -> QueryResponse:
        return cls(
            mode=mode or "answer",
            answer="No relevant content found in this textbook.",
            grounding_status="insufficient",
            insufficient_evidence=True,
            follow_up_question="Which chapter or textbook term should we look for?",
        )


class QuizQuestion(BaseModel):
    question: str
    options: list[str] = Field(default_factory=list)
    correct_answer: str = ""
    explanation: str = ""
    page_references: list[int] = Field(default_factory=list)


class QuizResponse(BaseModel):
    questions: list[QuizQuestion] = Field(default_factory=list)
    topic: str = ""
    citations: list[Citation] = Field(default_factory=list)
    tokens_used: TokenUsage = TokenUsage(prompt=0, completion=0)


class SummaryResponse(BaseModel):
    summary: str
    key_points: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    tokens_used: TokenUsage = TokenUsage(prompt=0, completion=0)


class StepByStepResponse(BaseModel):
    topic: str
    steps: list[str] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    tokens_used: TokenUsage = TokenUsage(prompt=0, completion=0)


class ClaimVerification(BaseModel):
    claim: str
    status: Literal["supported", "contradictory", "insufficient", "unverified"]
    method: Literal["heuristic", "semantic", "unavailable", "missing_page"] = "heuristic"
    evidence_text: str = ""
    page_numbers: list[int] = Field(default_factory=list)
    confidence: float = 0.0


class GroundingResult(BaseModel):
    has_ungrounded_citations: bool
    valid_citations: list[Citation]
    invalid_citations: list[Citation]
    claim_verifications: list[ClaimVerification] = Field(default_factory=list)


class XAIInspection(BaseModel):
    retrieval_strategy: str
    retrieval_scores: list[RetrievalScore] = Field(default_factory=list)
    ocr_confidence_warnings: list[str] = Field(default_factory=list)
    claim_verifications: list[ClaimVerification] = Field(default_factory=list)
    grounding_status: str = ""
