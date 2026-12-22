"""Provider protocols. ARCHITECTURE.md §4.1: only providers/* may import the OpenAI SDK.

`EmbeddingClient` is the RAG-027 contract; `providers/openai_embedding_client.py` (T-4.1) is
the only implementation that calls a real provider (ADR-005). `LLMClient` is the LLM_SPEC.md
§4.1 contract; `providers/openai_llm_client.py` (T-6.6) is its only implementation. Every test
uses a fake instead (`tests/fakes/embedding.py`, `tests/fakes/llm.py`, T-001).
"""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.schemas.llm import GroundedAnswerModel


class EmbeddingClient(Protocol):
    @property
    def model(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    async def embed_one(self, text: str) -> list[float]: ...

    async def embed_batch(self, texts: list[str]) -> list[list[float]]: ...


class EmbeddingDimensionMismatch(Exception):
    """RAG-028: a provider returned a vector whose length != the configured dimension.
    Vectors are never truncated or padded to fit — this is always a hard failure."""


class EmbeddingProviderError(Exception):
    """Raised by an `EmbeddingClient` after RAG-031's retry policy is exhausted on a
    non-timeout failure (a 4xx/5xx status or a non-timeout connection error), on a
    non-retryable provider error (400/401), or when the provider returns the wrong number of
    vectors for the batch (RAG-029, EC-08). Deliberately outside AppError/IngestionError
    (EH-008 pattern, mirrors `storage.base.StorageError`): each call site translates this into
    the error type appropriate for it — `IngestionError(EMBEDDING_PROVIDER_ERROR)` during
    ingestion, `UpstreamError(EMBEDDING_PROVIDER_ERROR)` for query-time embedding
    (`SEARCH_SPEC.md` §4.2 step 1, `ERROR_HANDLING.md` §3.2)."""


class EmbeddingTimeoutError(Exception):
    """Raised instead of `EmbeddingProviderError` when RAG-031's retry policy is exhausted and
    the *last* attempt's failure was a timeout specifically (`openai.APITimeoutError`), so
    callers can map it to `504 EMBEDDING_TIMEOUT` rather than `502 EMBEDDING_PROVIDER_ERROR`
    (`SEARCH_SPEC.md` §4.2 step 1, `ERROR_HANDLING.md` §6's `EMBEDDING_TIMEOUT_SECONDS`
    budget) — the two are the same retry policy, distinguished only by which exception the
    exhausted attempt raises."""


@dataclass(frozen=True)
class LLMUsage:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


@dataclass(frozen=True)
class LLMResult:
    """LLM-024. `parsed` is already schema-validated by the client (including any repair,
    LLM-050) — callers never see a `GroundedAnswerModel` that failed validation; that case is
    always one of the exceptions below instead."""

    model: str
    raw_json: str
    parsed: GroundedAnswerModel
    usage: LLMUsage
    latency_ms: int
    finish_reason: str
    repair_used: bool


class LLMClient(Protocol):
    async def generate_grounded_answer(
        self, *, question: str, context_block: str, allowed_chunk_ids: frozenset[UUID]
    ) -> LLMResult:
        """`allowed_chunk_ids` is embedded in the schema's description and asserted
        client-side (LLM-025) — defence in depth. The authoritative check remains
        `CitationValidator`'s set-membership test (`CIT-004`); this parameter never
        substitutes for it."""
        ...


class LLMProviderError(Exception):
    """Raised by an `LLMClient` after transport-retry exhaustion on a non-timeout failure, on
    a non-retryable 4xx, or when the single repair attempt (LLM-050) also fails schema
    validation (LLM-052 — despite the name, this is a provider-output failure, not a transport
    one; grouped here because both map to the same `502 LLM_PROVIDER_ERROR`/
    `LLM_INVALID_OUTPUT` family at the call site, distinguished by `code=`)."""


class LLMTimeoutError(Exception):
    """Mirrors `EmbeddingTimeoutError`: raised instead of `LLMProviderError` when the
    exhausted attempt's last failure was a timeout, so callers map to `504 LLM_TIMEOUT`
    rather than `502 LLM_PROVIDER_ERROR` (LLM_SPEC.md §9.3)."""


class LLMInvalidOutputError(Exception):
    """LLM-052: the repair attempt also failed schema validation, or `finish_reason ==
    "length"` (a truncated claim may be a half-true claim — LLM_SPEC.md §8's table treats
    truncation as invalid output, not as a partial answer). Maps to `502 LLM_INVALID_OUTPUT`."""


class LLMContentFilteredError(Exception):
    """`finish_reason == "content_filter"` (LLM_SPEC.md §9.3). Maps to `502
    LLM_CONTENT_FILTERED`."""
