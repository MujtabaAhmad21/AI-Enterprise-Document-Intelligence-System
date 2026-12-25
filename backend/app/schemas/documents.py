"""Document & chunk wire schemas. SCHEMA_CONTRACT.md §4."""

from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.base import APIModel, FilenameStr, ORMModel, UTCDatetime
from app.schemas.enums import DocumentStatus, IngestionFailureCode, IngestionStage, JobState


class DocumentResponse(ORMModel):
    id: UUID
    original_filename: FilenameStr
    content_type: str
    byte_size: int = Field(gt=0)
    status: DocumentStatus
    generation: int = Field(ge=1)
    original_purged: bool
    page_count: int | None
    chunk_count: int = Field(ge=0)
    token_count: int = Field(ge=0)
    failure_code: IngestionFailureCode | None
    failure_message: str | None = Field(default=None, max_length=2000)
    uploaded_by: UUID
    uploaded_at: UTCDatetime
    indexed_at: UTCDatetime | None


class IngestionSummary(APIModel):
    state: JobState
    stage: IngestionStage | None
    attempt_count: int = Field(ge=0)
    max_attempts: int = Field(ge=1)
    scheduled_at: UTCDatetime
    started_at: UTCDatetime | None
    finished_at: UTCDatetime | None
    stage_timings_ms: dict[str, int]


class DocumentStatistics(APIModel):
    avg_chunk_tokens: int | None = Field(default=None, ge=0)
    min_chunk_tokens: int | None = Field(default=None, ge=0)
    max_chunk_tokens: int | None = Field(default=None, ge=0)


class DocumentDetailResponse(DocumentResponse):
    ingestion: IngestionSummary
    statistics: DocumentStatistics


class IngestionProgress(APIModel):
    chunks_total: int = Field(ge=0)
    chunks_embedded: int = Field(ge=0)
    percent: int = Field(ge=0, le=100)

    @model_validator(mode="after")
    def _embedded_within_total(self) -> "IngestionProgress":
        if self.chunks_embedded > self.chunks_total:
            raise ValueError("chunks_embedded cannot exceed chunks_total")
        return self


class IngestionStatusResponse(APIModel):
    document_id: UUID
    status: DocumentStatus
    generation: int = Field(ge=1)
    stage: IngestionStage | None
    progress: IngestionProgress
    attempt_count: int = Field(ge=0)
    max_attempts: int = Field(ge=1)
    failure_code: IngestionFailureCode | None
    failure_message: str | None
    is_terminal: bool
    updated_at: UTCDatetime

    @model_validator(mode="after")
    def _terminal_consistency(self) -> "IngestionStatusResponse":
        expected = self.status in (DocumentStatus.INDEXED, DocumentStatus.FAILED)
        if self.is_terminal != expected:
            raise ValueError("is_terminal must be derived from status")
        if (self.failure_code is not None) != (self.status is DocumentStatus.FAILED):
            raise ValueError("failure_code must be set exactly when status is failed")
        return self


class ChunkResponse(ORMModel):
    id: UUID
    document_id: UUID
    generation: int = Field(ge=1)
    ordinal: int = Field(ge=0)
    content: str | None
    token_count: int = Field(gt=0)
    char_start: int = Field(ge=0)
    char_end: int = Field(gt=0)
    page_start: int | None = Field(default=None, ge=1)
    page_end: int | None = Field(default=None, ge=1)
    section_path: str | None = Field(default=None, max_length=512)


# ---- T-7.6: citation resolution (API-014/015). SCHEMA_CONTRACT.md §6.5. ----


class ChunkNeighbors(APIModel):
    previous: list[ChunkResponse] = Field(default_factory=list, max_length=3)
    next: list[ChunkResponse] = Field(default_factory=list, max_length=3)


class ChunkSourceResponse(APIModel):
    chunk_id: UUID
    document_id: UUID
    document_filename: FilenameStr
    document_status: DocumentStatus
    source_available: bool
    generation: int = Field(ge=1)
    is_current_generation: bool
    ordinal: int = Field(ge=0)
    content: str
    token_count: int = Field(gt=0)
    char_start: int
    char_end: int
    page_start: int | None
    page_end: int | None
    section_path: str | None
    neighbors: ChunkNeighbors


class CitationResolveRequest(APIModel):
    chunk_ids: list[UUID] = Field(min_length=1, max_length=50)
    context_window: int = Field(default=0, ge=0, le=3)


class CitationResolveResponse(APIModel):
    items: list[ChunkSourceResponse]
    missing: list[UUID]
