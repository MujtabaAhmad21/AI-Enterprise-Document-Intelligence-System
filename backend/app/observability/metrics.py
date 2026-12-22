"""T-5.9/T-6.11: retrieval, confidence/grounding, and LLM+embedding cost metrics.
OBSERVABILITY.md §5.3-§5.5.

Scoped to what T-5.9/T-6.11 actually need — HTTP (§5.1), ingestion (§5.2), and system (§5.6)
metrics are still not emitted anywhere in this codebase; building those now would be a bigger,
unrelated undertaking than either task asked for. `app/api/routers/metrics.py` exposes
whatever is registered here via Prometheus's default registry.

OBS-004's acceptance criterion ("emitted with no UUID labels"): every label here is a small,
closed set of values — a channel name, a refusal code, a model name, an outcome/direction
enum — never a chunk/document/answer id. A metric with a UUID label is a cardinality
explosion waiting to happen; this is a hard rule, not a style preference, for every metric
added here or in later phases.
"""

from prometheus_client import Counter, Histogram

# 0.0 .. 1.0 in steps of 0.05, per OBSERVABILITY.md §5.3/§5.4 (both confidence and similarity
# are stated in these terms).
_UNIT_BUCKETS = [round(i * 0.05, 2) for i in range(21)]

# ---- §5.3 Retrieval (T-5.9) ----

# SEARCH_SPEC.md §11's "Fusion + ranking + confidence" performance-budget row is one number
# for one reason: it's all in-process, no I/O. "fusion" here covers exactly that stretch of
# retrieve() — merge, exact-cosine recompute, RRF, ranking, and confidence evaluation — as one
# timed block, distinct from "vector"/"keyword" (each channel's own DB round trip) and "total"
# (the whole retrieve() call, embedding included).
retrieval_duration_seconds = Histogram(
    "retrieval_duration_seconds",
    "Wall time for one retrieval channel or phase.",
    labelnames=("channel",),
)

retrieval_candidates = Histogram(
    "retrieval_candidates",
    "Size of the merged candidate set (post-merge, pre-ranking) for one retrieval.",
)

retrieval_top_similarity = Histogram(
    "retrieval_top_similarity",
    "Best cosine similarity in R_conf (0 when R_conf is empty) for one retrieval.",
    buckets=_UNIT_BUCKETS,
)

retrieval_empty_total = Counter(
    "retrieval_empty_total",
    "Retrievals whose R_conf (the confidence window) was empty, by refusal code.",
    labelnames=("reason",),
)

# ---- §5.4 Confidence and grounding (T-6.11) ----

answer_confidence = Histogram(
    "answer_confidence",
    "The confidence value computed for one answer request, by decision.",
    labelnames=("decision",),
    buckets=_UNIT_BUCKETS,
)

answers_total = Counter(
    "answers_total",
    "Every answer request, by outcome. refusal_code is empty string for status=answered.",
    labelnames=("status", "refusal_code"),
)

answer_duration_seconds = Histogram(
    "answer_duration_seconds",
    "End-to-end server time for one answer request, by status.",
    labelnames=("status",),
)

citations_per_answer = Histogram(
    "citations_per_answer",
    "Number of citations surviving validation on one answered response.",
    buckets=(0, 1, 2, 3, 4, 5, 6, 8, 10, 15, 20),
)

citations_dropped_total = Counter(
    "citations_dropped_total",
    "The fabrication canary (OBS-018): citations dropped by CIT-004..CIT-006, by reason.",
    labelnames=("reason",),
)

answer_retrieved_chunks = Histogram(
    "answer_retrieved_chunks",
    "Chunks that made it into the assembled context (post token-budget) for one request.",
)

# ---- §5.5 LLM and cost (T-6.11) ----

llm_calls_total = Counter(
    "llm_calls_total",
    "Every LLM provider call, by model and outcome.",
    labelnames=("model", "outcome"),
)

llm_latency_seconds = Histogram(
    "llm_latency_seconds", "Wall time for one LLM provider call, by model.", labelnames=("model",)
)

llm_tokens_total = Counter(
    "llm_tokens_total",
    "Prompt/completion tokens spent on LLM calls, by model and direction.",
    labelnames=("model", "direction"),
)

llm_repair_total = Counter(
    "llm_repair_total",
    "LLM calls that needed the single structural repair attempt (LLM-050).",
    labelnames=("model",),
)

embedding_calls_total = Counter(
    "embedding_calls_total",
    "Every embedding provider call, by model and outcome.",
    labelnames=("model", "outcome"),
)

embedding_tokens_total = Counter(
    "embedding_tokens_total", "Tokens spent on embedding calls, by model.", labelnames=("model",)
)
