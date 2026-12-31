"""T-6.3: context assembly. RAG_SPEC.md §6 (A1-A8), RAG-037, LLM_SPEC.md §6 (rendering)."""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID
from xml.sax.saxutils import escape

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document, DocumentChunk
from app.retrieval.fusion import RankedCandidate

# RAG_SPEC.md §6 A4: the <chunk ...> open/close tag line's own token cost, charged against the
# budget alongside the chunk's own token_count.
_CHUNK_ENVELOPE_TOKENS = 24


@dataclass(frozen=True)
class IncludedChunk:
    """One chunk that made it into the assembled context — everything a caller needs to cite
    it, trace it, or explain why it was chosen, without a second database round trip."""

    context_index: int  # RAG-039: what the model sees (1..n)
    chunk_id: UUID  # RAG-039: what the model must return
    document_id: UUID
    document_filename: str
    ordinal: int
    content: str  # needed downstream for CIT-005's verbatim-span check
    token_count: int
    page_start: int | None
    page_end: int | None
    section_path: str | None
    cosine_similarity: Decimal
    rank: int


@dataclass(frozen=True)
class ContextAssembly:
    context_block: str
    included: list[IncludedChunk]


@dataclass(frozen=True)
class _ChunkRow:
    document_filename: str
    ordinal: int
    content: str
    token_count: int
    page_start: int | None
    page_end: int | None
    section_path: str | None


async def assemble_context(
    session: AsyncSession, r_context: list[RankedCandidate], *, budget_tokens: int
) -> ContextAssembly:
    """A1-A8. `r_context` arrives already sorted by fused rank ascending (§6 S1-S2, carried
    through `fusion.context_candidates`), which is exactly A1's required order — no re-sort
    needed here.
    """
    if not r_context:
        return ContextAssembly(context_block="", included=[])

    rows_by_chunk = await _fetch_chunk_rows(session, [c.chunk_id for c in r_context])

    budget = budget_tokens
    selected: list[tuple[RankedCandidate, _ChunkRow]] = []
    for candidate in r_context:  # A1 order
        row = rows_by_chunk[candidate.chunk_id]
        cost = row.token_count + _CHUNK_ENVELOPE_TOKENS
        if cost > budget:  # A4: skip, never truncate (RAG-037)
            continue
        selected.append((candidate, row))
        budget -= cost

    if not selected:  # A5: caller turns this into a NO_CANDIDATES refusal
        return ContextAssembly(context_block="", included=[])

    # A6: presentation order is document/ordinal, not relevance (RAG-038).
    selected.sort(key=lambda pair: (str(pair[0].document_id), pair[1].ordinal))

    included: list[IncludedChunk] = []
    chunk_elements: list[str] = []
    for context_index, (candidate, row) in enumerate(selected, start=1):  # A7
        included.append(
            IncludedChunk(
                context_index=context_index,
                chunk_id=candidate.chunk_id,
                document_id=candidate.document_id,
                document_filename=row.document_filename,
                ordinal=row.ordinal,
                content=row.content,
                token_count=row.token_count,
                page_start=row.page_start,
                page_end=row.page_end,
                section_path=row.section_path,
                cosine_similarity=candidate.cosine_similarity,
                rank=candidate.rank,
            )
        )
        chunk_elements.append(_render_chunk_element(context_index, candidate.chunk_id, row))

    return ContextAssembly(context_block="\n".join(chunk_elements), included=included)  # A8


async def _fetch_chunk_rows(session: AsyncSession, chunk_ids: list[UUID]) -> dict[UUID, _ChunkRow]:
    stmt = (
        select(
            DocumentChunk.id,
            DocumentChunk.ordinal,
            DocumentChunk.content,
            DocumentChunk.token_count,
            DocumentChunk.page_start,
            DocumentChunk.page_end,
            DocumentChunk.section_path,
            Document.original_filename,
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.id.in_(chunk_ids))
    )
    rows = (await session.execute(stmt)).all()
    return {
        row.id: _ChunkRow(
            document_filename=row.original_filename,
            ordinal=row.ordinal,
            content=row.content,
            token_count=row.token_count,
            page_start=row.page_start,
            page_end=row.page_end,
            section_path=row.section_path,
        )
        for row in rows
    }


def _render_chunk_element(context_index: int, chunk_id: UUID, row: _ChunkRow) -> str:
    """LLM_SPEC.md §6. LLM-040: body and attribute values are XML-escaped so a document
    cannot forge a closing tag or inject an attribute. LLM-041: metadata lives in attributes,
    content is the element body — the model is told this in the system prompt, and it is true
    only because this function actually keeps them apart."""
    attrs = [f'index="{context_index}"', f'id="{chunk_id}"']
    attrs.append(f'document="{_escape_attr(row.document_filename)}"')
    if row.page_start is not None:
        page = (
            str(row.page_start)
            if row.page_end is None or row.page_end == row.page_start
            else f"{row.page_start}-{row.page_end}"
        )
        attrs.append(f'page="{page}"')
    if row.section_path is not None:
        attrs.append(f'section="{_escape_attr(row.section_path)}"')
    return f"<chunk {' '.join(attrs)}>\n{escape(row.content)}\n</chunk>"


def _escape_attr(value: str) -> str:
    return escape(value, {'"': "&quot;"})
