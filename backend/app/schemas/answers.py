"""Answer & citation wire schemas. SCHEMA_CONTRACT.md §6, API-011..013."""

from decimal import Decimal
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.base import APIModel, FilenameStr, QuestionStr, Score4, Unit4, UTCDatetime
from app.schemas.enums import AnswerStatus, MatchedBy, RefusalCode


class AnswerRequest(APIModel):
    question: QuestionStr
    document_ids: list[UUID] | None = Field(default=None, max_length=50)
    top_k: int = Field(default=8, ge=1, le=20)


class CitationResponse(APIModel):
    marker: int = Field(ge=1)
    chunk_id: UUID
    document_id: UUID
    document_filename: FilenameStr
    page_start: int | None
    page_end: int | None
    section_path: str | None
    quoted_span: str | None = Field(max_length=500)
    cosine_similarity: Score4
    rank: int = Field(ge=1)
    source_available: bool


class RetrievalTraceItem(APIModel):
    chunk_id: UUID
    document_id: UUID
    rank: int = Field(ge=1)
    matched_by: MatchedBy
    vector_rank: int | None = Field(ge=1)
    keyword_rank: int | None = Field(ge=1)
    cosine_similarity: Score4
    keyword_score: Score4 | None
    fused_score: Decimal = Field(ge=0, decimal_places=6)
    included_in_context: bool


class NearestDocument(APIModel):
    document_id: UUID
    document_filename: FilenameStr
    top_similarity: Score4


class RetrievalSummary(APIModel):
    candidate_count: int = Field(ge=0)
    retrieved_chunk_count: int = Field(ge=0)
    context_token_count: int = Field(ge=0)
    top_similarity: Score4 | None
    document_filter: list[UUID] | None
    trace: list[RetrievalTraceItem]
    nearest_documents: list[NearestDocument] = Field(default_factory=list)


class ModelsUsed(APIModel):
    embedding: str
    llm: str | None  # None proves no LLM call occurred


class TokenUsage(APIModel):
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)


class AnswerResponse(APIModel):
    id: UUID
    status: AnswerStatus
    question: str | None  # None once redacted — SC-025
    answer: str | None
    message: str | None  # populated only on refusal, from a fixed template
    citations: list[CitationResponse]
    confidence: Unit4
    threshold: Unit4
    refusal_code: RefusalCode | None
    retrieval: RetrievalSummary
    models: ModelsUsed
    usage: TokenUsage | None
    latency_ms: int = Field(ge=0)
    created_at: UTCDatetime

    @model_validator(mode="after")
    def _enforce_grounding_invariants(self) -> "AnswerResponse":
        if self.status is AnswerStatus.ANSWERED:
            # INV-002, BR-006
            if not self.citations:
                raise ValueError("an answered response must carry at least one citation")
            if self.answer is None or not self.answer.strip():
                raise ValueError("an answered response must carry answer text")
            if self.refusal_code is not None or self.models.llm is None:
                raise ValueError("answered responses must name an LLM and carry no refusal code")
            # INV-004
            if self.confidence < self.threshold:
                raise ValueError("confidence below threshold cannot be answered")
        else:
            # INV-003, BR-007
            if self.citations:
                raise ValueError("a refusal must carry zero citations")
            if self.answer is not None:
                raise ValueError("a refusal must not carry answer text")
            if self.refusal_code is None:
                raise ValueError("a refusal must carry a refusal_code")
            if self.models.llm is not None or self.usage is not None:
                raise ValueError("a refusal must prove that no LLM call was made")
            if self.retrieval.context_token_count != 0:
                raise ValueError("a refusal assembles no context")
        # INV-027: markers contiguous from 1
        markers = [c.marker for c in self.citations]
        if markers != list(range(1, len(markers) + 1)):
            raise ValueError("citation markers must be contiguous starting at 1")
        # INV-001 is enforced against the assembled context by CitationValidator, not here.
        return self


class AnswerSummary(APIModel):
    id: UUID
    question: str | None  # None once redacted — SC-025
    status: AnswerStatus
    confidence: Unit4
    refusal_code: RefusalCode | None
    citation_count: int = Field(ge=0)
    latency_ms: int = Field(ge=0)
    created_at: UTCDatetime
