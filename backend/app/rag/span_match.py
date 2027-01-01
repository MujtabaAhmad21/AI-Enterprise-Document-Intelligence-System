"""T-7.2: `span_matches` — the verbatim check. CITATION_SPEC.md §5.1 (M1-M3, CIT-005a...d).

Extracted verbatim from Phase 6's inline `app/services/answer_service.py::_span_matches` (see
that module's Phase 6 docstring for the "prerequisite bleed" history) — no behaviour change.
"""

import re
import unicodedata

# CIT-005c: prevents a degenerate span like "the" from trivially matching any chunk.
CITATION_MIN_SPAN_CHARS = 12

_QUOTE_FOLD = {
    "‘": "'",
    "’": "'",
    "“": '"',
    "”": '"',
    "–": "-",
    "—": "-",
    "−": "-",
}
_WHITESPACE_RUN = re.compile(r"\s+")


def fold(text: str) -> str:
    """CIT-005a M1: NFKC normalise, fold curly quotes/dashes to ASCII, collapse whitespace."""
    text = unicodedata.normalize("NFKC", text)
    for src, dst in _QUOTE_FOLD.items():
        text = text.replace(src, dst)
    return _WHITESPACE_RUN.sub(" ", text).strip()


def span_matches(span: str, content: str) -> bool:
    """CIT-005: M1-M3. Folding, never fuzzy matching (CIT-005b).

    CIT-005d: a span that fails only M3 (too short) is dropped like any other failure — it is
    never "repaired" by widening it. There is no widening code path here to accidentally add
    one; this function only ever answers the yes/no question, it never rewrites `span`.
    """
    folded_span = fold(span)
    if len(folded_span) < CITATION_MIN_SPAN_CHARS:
        return False
    return folded_span in fold(content)
