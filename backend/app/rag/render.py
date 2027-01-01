"""T-7.3: marker assignment and answer rendering. CITATION_SPEC.md §4.2, CIT-001, CIT-004a/b.

Extracted from Phase 6's inline `app/services/answer_service.py::_render_answer` — same
algorithm, no behaviour change. New in Phase 7: `_assert_bijection` makes CIT-004b's "every
`[n]` in `answer_text` MUST have a matching `citations[].marker`, and every citation MUST
appear at least once in the text" an explicit, executed check (TEST-317) rather than an
invariant that merely happens to hold because both sides are built from the same loop. It
raises rather than using a bare `assert` so the guarantee survives `python -O` — CIT-004b
requires a `500`, not a silently-skipped check, on violation.
"""

import re
from dataclasses import dataclass

from app.rag.citation_validator import ValidatedCitation, ValidatedClaim

# CIT-004a: the one marker format the frontend is allowed to parse (`\[(\d+)\]`).
_MARKER_RE = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True)
class FlatCitation:
    """One (claim, citation) pair, flattened and indexed — everything needed to build one
    `AnswerCitation` row or one `CitationResponse` without re-deriving position from a nested
    structure."""

    claim_index: int
    citation: ValidatedCitation
    marker: int


def render_answer(claims: list[ValidatedClaim]) -> tuple[str, list[FlatCitation]]:
    """RAG-022/CIT-001/CIT-004a: markers are assigned 1..n over the flattened
    (claim, citation) sequence in the order claims and their citations appear — matching the
    `UNIQUE(answer_id, marker)` constraint, which requires one marker per citation row even
    when the same chunk is cited by two different claims."""
    marker = 0
    rendered: list[str] = []
    flattened: list[FlatCitation] = []
    for claim_index, claim in enumerate(claims):
        marker_text = ""
        for citation in claim.citations:
            marker += 1
            marker_text += f"[{marker}]"
            flattened.append(
                FlatCitation(claim_index=claim_index, citation=citation, marker=marker)
            )
        rendered.append(f"{claim.text} {marker_text}")
    text = " ".join(rendered)
    _assert_bijection(text, flattened)
    return text, flattened


def _assert_bijection(text: str, flattened: list[FlatCitation]) -> None:
    """CIT-004b/TEST-317: every `[n]` in `text` has a matching citation and vice versa,
    markers contiguous from 1 (INV-027). Deliberately not a bare `assert` — see module
    docstring."""
    markers_in_text = sorted(int(m) for m in _MARKER_RE.findall(text))
    markers_in_citations = sorted(f.marker for f in flattened)
    if markers_in_text != markers_in_citations:
        raise AssertionError(
            "CIT-004b violation: markers rendered in answer_text "
            f"{markers_in_text} do not match citation markers {markers_in_citations}"
        )
    if markers_in_citations != list(range(1, len(markers_in_citations) + 1)):
        raise AssertionError(
            f"INV-027 violation: citation markers {markers_in_citations} are not contiguous "
            "from 1"
        )
