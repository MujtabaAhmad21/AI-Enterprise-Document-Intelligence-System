"""T-5.6: the confidence evaluator. SEARCH_SPEC.md §7 (C1-C7), TEST-302.

SR-015: a pure function of retrieval scores. No session, no client, no clock, no randomness.
SR-002: all arithmetic is `Decimal` with `ROUND_HALF_EVEN` — binary floats are prohibited in
this path because `NFR-004` requires bit-reproducible confidence values and `SEARCH_SPEC` §8's
gate is an equality-sensitive comparison.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

from app.config import settings
from app.schemas.enums import AnswerStatus, RefusalCode

_FOUR_PLACES = Decimal("0.0001")


def _decimal(value: float) -> Decimal:
    """Settings are plain `float` (validated by pydantic's numeric `Field`s); converting via
    `str()` avoids binary-float noise (`Decimal(0.45)` != `Decimal("0.45")`)."""
    return Decimal(str(value))


@dataclass(frozen=True)
class ConfidenceReport:
    """SEARCH_SPEC.md §7's emitted shape. Not a wire schema yet — Phase 6 folds this into
    `AnswerResponse`/`Answer.confidence_report` once that schema exists; `decision` reuses
    `AnswerStatus` rather than a parallel sufficient/insufficient enum because that is
    literally the value Phase 6 persists to `Answer.status`.
    """

    confidence: Decimal
    top_similarity: Decimal
    mean_top3_similarity: Decimal
    qualifying_chunk_count: int
    coverage: Decimal
    threshold: Decimal
    weights: dict[str, Decimal]
    decision: AnswerStatus
    refusal_code: RefusalCode | None


def evaluate_confidence(
    similarities: list[Decimal], *, corpus_has_eligible_chunks: bool
) -> ConfidenceReport:
    """`similarities` is `R_conf` (§6 step S3): the raw, unfiltered top-`TOP_K` window's
    cosine similarities, in any order — this function sorts them itself (`SR-024`).

    `corpus_has_eligible_chunks` disambiguates the two empty-`R` refusal codes at step C1
    (`EMPTY_CORPUS` vs `NO_CANDIDATES`) — a distinction `R` alone cannot make.
    """
    tau_conf = _decimal(settings.answer_confidence_threshold)
    tau_sim = _decimal(settings.retrieval_min_cosine)
    weights = {
        "top1": _decimal(settings.confidence_weight_top1),
        "top3": _decimal(settings.confidence_weight_top3),
        "coverage": _decimal(settings.confidence_weight_coverage),
    }

    if not similarities:  # Step C1
        return ConfidenceReport(
            confidence=Decimal("0.0000"),
            top_similarity=Decimal("0.0000"),
            mean_top3_similarity=Decimal("0.0000"),
            qualifying_chunk_count=0,
            coverage=Decimal("0.0000"),
            threshold=tau_conf,
            weights=weights,
            decision=AnswerStatus.INSUFFICIENT_CONTEXT,
            refusal_code=(
                RefusalCode.EMPTY_CORPUS
                if not corpus_has_eligible_chunks
                else RefusalCode.NO_CANDIDATES
            ),
        )

    clamped = [max(Decimal(0), min(Decimal(1), s)) for s in similarities]  # Step C2
    s_sorted = sorted(clamped, reverse=True)  # Step C3
    top1 = s_sorted[0]

    top3_window = s_sorted[: min(3, len(s_sorted))]  # Step C4
    top3 = (sum(top3_window) / Decimal(len(top3_window))).quantize(
        _FOUR_PLACES, rounding=ROUND_HALF_EVEN
    )

    n_qual = sum(1 for s in clamped if s >= tau_sim)  # Step C5
    coverage = (
        Decimal(min(n_qual, settings.confidence_coverage_target))
        / Decimal(settings.confidence_coverage_target)
    ).quantize(_FOUR_PLACES, rounding=ROUND_HALF_EVEN)

    confidence = (
        weights["top1"] * top1 + weights["top3"] * top3 + weights["coverage"] * coverage
    ).quantize(_FOUR_PLACES, rounding=ROUND_HALF_EVEN)  # Step C6

    r_context_empty = n_qual == 0  # R_context = [s in R where s >= tau_sim]; same predicate.
    sufficient = confidence >= tau_conf and not r_context_empty  # Step C7
    refusal_code = None
    if not sufficient:
        refusal_code = RefusalCode.NO_CANDIDATES if r_context_empty else RefusalCode.LOW_CONFIDENCE

    return ConfidenceReport(
        confidence=confidence,
        top_similarity=top1,
        mean_top3_similarity=top3,
        qualifying_chunk_count=n_qual,
        coverage=coverage,
        threshold=tau_conf,
        weights=weights,
        decision=AnswerStatus.ANSWERED if sufficient else AnswerStatus.INSUFFICIENT_CONTEXT,
        refusal_code=refusal_code,
    )
