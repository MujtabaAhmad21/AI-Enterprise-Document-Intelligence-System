"""T-7.1: `CitationValidator`. CITATION_SPEC.md §5 (CIT-004, CIT-005, CIT-006).

Extracted from Phase 6's inline `app/services/answer_service.py::_validate_citations` — same
algorithm, same drop-only guarantee (RAG-047: never adds, never rewrites a citation), no
behaviour change. The one deliberate difference from the Phase 6 version: `validate_citations`
takes `Iterable[CitableChunk]` — a narrow structural type — rather than
`list[app.rag.context.IncludedChunk]` directly. `IncludedChunk` already satisfies
`CitableChunk` (it carries every attribute this module reads and more), so
`app.services.answer_service` passes its `assembly.included` straight through with no
conversion. The narrowing matters for `T-7.6`'s citation-resolution endpoints, which have
their own chunk-shaped data and no reason to depend on context assembly's dataclass.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from app.rag.span_match import span_matches
from app.schemas.llm import GroundedAnswerModel


class CitableChunk(Protocol):
    """Structural type: exactly the fields `validate_citations` reads from one assembled
    chunk. `chunk_id` is what the model must have cited; the rest is what a surviving
    citation carries forward (CITATION_SPEC.md §2). Declared as read-only `@property` members
    (rather than plain attributes) so a frozen dataclass — `IncludedChunk` included — satisfies
    the protocol: mypy treats plain-attribute Protocol members as read-write by default, which
    a frozen dataclass's read-only fields cannot structurally match."""

    @property
    def chunk_id(self) -> UUID: ...
    @property
    def document_id(self) -> UUID: ...
    @property
    def content(self) -> str: ...
    @property
    def cosine_similarity(self) -> Decimal: ...
    @property
    def rank(self) -> int: ...


@dataclass(frozen=True)
class ValidatedCitation:
    chunk_id: UUID
    document_id: UUID
    quoted_span: str
    cosine_similarity: Decimal
    rank: int


@dataclass(frozen=True)
class ValidatedClaim:
    text: str
    citations: list[ValidatedCitation]


@dataclass(frozen=True)
class ValidationOutcome:
    claims: list[ValidatedClaim]
    citations_proposed: int
    citations_dropped: dict[str, int] = field(default_factory=dict)


def validate_citations(
    parsed: GroundedAnswerModel, included: Iterable[CitableChunk]
) -> ValidationOutcome:
    """CITATION_SPEC.md §5, steps V3-V6 (V1/V2 — JSON parse + schema validation — already
    happened inside the LLM client, LLM-050). Drops only; never adds, never rewrites
    (RAG-047)."""
    by_id = {c.chunk_id: c for c in included}
    dropped: dict[str, int] = {}
    citations_proposed = 0
    valid_claims: list[ValidatedClaim] = []

    for claim in parsed.claims:
        valid_citations: list[ValidatedCitation] = []
        seen_chunk_ids: set[UUID] = set()
        for cit in claim.citations:
            citations_proposed += 1
            chunk = by_id.get(cit.chunk_id)
            if chunk is None:  # CIT-004: existence
                dropped["unknown_chunk_id"] = dropped.get("unknown_chunk_id", 0) + 1
                continue
            if not span_matches(cit.quoted_span, chunk.content):  # CIT-005: verbatim
                dropped["span_not_verbatim"] = dropped.get("span_not_verbatim", 0) + 1
                continue
            if chunk.chunk_id in seen_chunk_ids:  # CIT-006: uniqueness within a claim
                dropped["duplicate_in_claim"] = dropped.get("duplicate_in_claim", 0) + 1
                continue
            seen_chunk_ids.add(chunk.chunk_id)
            valid_citations.append(
                ValidatedCitation(
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    quoted_span=cit.quoted_span,
                    cosine_similarity=chunk.cosine_similarity,
                    rank=chunk.rank,
                )
            )
        if not valid_citations:  # SC-018/BR-006: an unsupported claim
            dropped["no_valid_citations"] = dropped.get("no_valid_citations", 0) + 1
            continue
        valid_claims.append(ValidatedClaim(text=claim.text, citations=valid_citations))

    return ValidationOutcome(
        claims=valid_claims, citations_proposed=citations_proposed, citations_dropped=dropped
    )
