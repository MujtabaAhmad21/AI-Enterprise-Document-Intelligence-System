"""The OpenAI embedding provider (ADR-005, RAG-027..032). The only module allowed to import
`openai` for embeddings (ARCHITECTURE.md §4.1) — services depend on `providers.base.EmbeddingClient`
instead.
"""

import asyncio
import random

from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI
from openai.types.create_embedding_response import CreateEmbeddingResponse

from app.observability.metrics import embedding_calls_total, embedding_tokens_total
from app.providers.base import (
    EmbeddingDimensionMismatch,
    EmbeddingProviderError,
    EmbeddingTimeoutError,
)

# RAG-031: retry only on these; 400/401 are never retried.
_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


class OpenAIEmbeddingClient:
    """RAG-027..032.

    Retries happen *inside* `embed_batch`, against the same batch, so a transient provider
    error never forces the ingestion stage to re-embed chunks that already succeeded
    (T-4.3/ING-025's ambiguity about batch-level vs job-level retry is resolved here: this is
    the batch-level retry ING-025 asks for).
    """

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dimension: int,
        timeout_seconds: float,
        max_attempts: int,
        base_url: str | None = None,
        client: AsyncOpenAI | None = None,
    ) -> None:
        self._model = model
        self._dimension = dimension
        self._max_attempts = max_attempts
        # max_retries=0: the SDK's own retry loop is disabled so RAG-031's exact backoff
        # schedule and status-code allowlist are the only retry policy in effect.
        self._client = client or AsyncOpenAI(
            api_key=api_key, base_url=base_url, timeout=timeout_seconds, max_retries=0
        )

    @property
    def model(self) -> str:
        return self._model

    @property
    def dimension(self) -> int:
        return self._dimension

    async def embed_one(self, text: str) -> list[float]:
        return (await self.embed_batch([text]))[0]

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        try:
            vectors = await self._embed_batch(texts)
        except EmbeddingTimeoutError:
            embedding_calls_total.labels(model=self._model, outcome="timeout").inc()
            raise
        except (EmbeddingProviderError, EmbeddingDimensionMismatch):
            embedding_calls_total.labels(model=self._model, outcome="provider_error").inc()
            raise
        embedding_calls_total.labels(model=self._model, outcome="success").inc()
        return vectors

    async def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        for attempt in range(1, self._max_attempts + 1):
            try:
                response = await self._client.embeddings.create(
                    input=texts, model=self._model, dimensions=self._dimension
                )
            except APIStatusError as exc:
                self._reraise_if_exhausted(
                    exc,
                    retryable=exc.status_code in _RETRYABLE_STATUS_CODES,
                    attempt=attempt,
                    on_exhaustion=EmbeddingProviderError,
                )
            except APITimeoutError as exc:
                # Caught ahead of APIConnectionError (its own superclass) so an exhausted
                # timeout maps to 504, not 502 (SEARCH_SPEC.md §4.2 step 1).
                self._reraise_if_exhausted(
                    exc, retryable=True, attempt=attempt, on_exhaustion=EmbeddingTimeoutError
                )
            except APIConnectionError as exc:
                self._reraise_if_exhausted(
                    exc, retryable=True, attempt=attempt, on_exhaustion=EmbeddingProviderError
                )
            else:
                if response.usage is not None:
                    embedding_tokens_total.labels(model=self._model).inc(
                        response.usage.total_tokens
                    )
                return self._validate(texts, response)

            await asyncio.sleep(self._backoff_seconds(attempt))

        raise AssertionError("unreachable: loop always returns or raises")

    def _reraise_if_exhausted(
        self,
        exc: Exception,
        *,
        retryable: bool,
        attempt: int,
        on_exhaustion: type[Exception],
    ) -> None:
        if not retryable or attempt == self._max_attempts:
            raise on_exhaustion(str(exc)) from exc

    def _backoff_seconds(self, attempt: int) -> float:
        # RAG-031: 1 s / 4 s / 16 s, +/-20% jitter — same base*4^n shape as the ingestion
        # job-level backoff (ingestion_service._fail_or_retry).
        base = float(4 ** (attempt - 1))
        return base + base * random.uniform(-0.2, 0.2)

    def _validate(self, texts: list[str], response: CreateEmbeddingResponse) -> list[list[float]]:
        # RAG-029: assert count and restore order explicitly rather than trusting transmission
        # order, even though the API documents `index` as already-ordered.
        vectors = [item.embedding for item in sorted(response.data, key=lambda item: item.index)]
        if len(vectors) != len(texts):
            raise EmbeddingProviderError(
                f"Embedding provider returned {len(vectors)} vectors for {len(texts)} inputs."
            )
        for vector in vectors:
            if len(vector) != self._dimension:
                raise EmbeddingDimensionMismatch(
                    f"Embedding provider returned a {len(vector)}-dimension vector; "
                    f"expected {self._dimension}."
                )
        return vectors
