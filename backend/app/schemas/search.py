"""Search wire schemas. SCHEMA_CONTRACT.md §5, API-010."""

from decimal import Decimal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.schemas.base import APIModel, FilenameStr, QuestionStr, Score4
from app.schemas.enums import MatchedBy


class SearchRequest(APIModel):
    query: QuestionStr
    document_ids: list[UUID] | None = Field(default=None, max_length=50)
    top_k: int = Field(default=8, ge=1, le=50)
    min_similarity: Score4 = Field(default=Decimal("0.30"))

    @field_validator("document_ids")
    @classmethod
    def _dedupe(cls, v: list[UUID] | None) -> list[UUID] | None:
        if v is None:
            return None
        if len(set(v)) != len(v):
            raise ValueError("document_ids must not contain duplicates")
        return v


class SearchResultItem(APIModel):
    chunk_id: UUID
    document_id: UUID
    document_filename: FilenameStr
    ordinal: int = Field(ge=0)
    content: str
    page_start: int | None
    page_end: int | None
    section_path: str | None
    matched_by: MatchedBy
    vector_rank: int | None = Field(ge=1)
    keyword_rank: int | None = Field(ge=1)
    cosine_similarity: Score4
    keyword_score: Score4 | None
    fused_score: Decimal = Field(ge=0, decimal_places=6)
    rank: int = Field(ge=1)

    @model_validator(mode="after")
    def _matched_by_agrees_with_ranks(self) -> "SearchResultItem":
        has_v, has_k = self.vector_rank is not None, self.keyword_rank is not None
        expected = (
            MatchedBy.BOTH
            if (has_v and has_k)
            else (MatchedBy.VECTOR if has_v else MatchedBy.KEYWORD)
        )
        if self.matched_by is not expected:
            raise ValueError("matched_by must agree with the populated ranks")
        return self


class SearchResponse(APIModel):
    query: str
    normalized_query: str
    top_k: int
    returned: int = Field(ge=0)
    candidate_count: int = Field(ge=0)
    embedding_model: str
    latency_ms: int = Field(ge=0)
    results: list[SearchResultItem]
