"""T-6.6/T-6.8: the OpenAI LLM provider (ADR-005, LLM_SPEC.md §4, §9). The only module allowed
to import `openai` for grounded-answer generation (ARCHITECTURE.md §4.1).
"""

import asyncio
import random
import time
from uuid import UUID

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    ContentFilterFinishReasonError,
    LengthFinishReasonError,
)
from openai.types.chat import ChatCompletionMessageParam, ParsedChatCompletion

from app.llm.prompts import SYSTEM_PROMPT
from app.observability.metrics import (
    llm_calls_total,
    llm_latency_seconds,
    llm_repair_total,
    llm_tokens_total,
)
from app.providers.base import (
    LLMContentFilteredError,
    LLMInvalidOutputError,
    LLMProviderError,
    LLMResult,
    LLMTimeoutError,
    LLMUsage,
)
from app.schemas.llm import GroundedAnswerModel

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})

# LLM-051: structural only — never names which citation or chunk was wrong. The single repair
# message the whole client ever sends, regardless of which structural failure triggered it,
# since with strict structured outputs (server-side schema enforcement) the only failures that
# reach this point are "didn't finish" (truncation) or "declined outright" (refusal), neither
# of which has a specific field path to report the way a hand-rolled JSON validator would.
_REPAIR_MESSAGE = (
    "Your previous response did not return a complete JSON object matching the required "
    "schema. Return only a JSON object matching the schema."
)


class OpenAILLMClient:
    """LLM_SPEC.md §4.1/§9. Retries happen inside `generate_grounded_answer`: transport
    retries (§9.1) wrap every individual call, and exactly one structural repair call (§9.2,
    LLM-050) is made if the first call doesn't yield a usable parsed result.

    LLM-025's "embedded in the schema's description and asserted client-side" is satisfied by
    `GroundedAnswerModel`'s own static field descriptions (LLM_SPEC.md §7) — this client does
    not additionally enumerate `allowed_chunk_ids` into the schema or reject citations itself;
    `CitationValidator` (Phase 7) is the sole authoritative check (LLM-025's own words:
    "defence in depth, not delegation"). `allowed_chunk_ids` is accepted for Protocol
    conformance and is available here if a future revision wants deeper client-side checks.
    """

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        temperature: float,
        seed: int,
        max_output_tokens: int,
        timeout_seconds: float,
        max_attempts: int,
        base_url: str | None = None,
        client: AsyncOpenAI | None = None,
    ) -> None:
        self._model = model
        self._temperature = temperature
        self._seed = seed
        self._max_output_tokens = max_output_tokens
        # max_retries=0: the SDK's own retry loop is disabled so §9.1's exact backoff schedule
        # and status-code allowlist are the only retry policy in effect (mirrors
        # OpenAIEmbeddingClient).
        self._client = client or AsyncOpenAI(
            api_key=api_key, base_url=base_url, timeout=timeout_seconds, max_retries=0
        )
        self._max_attempts = max_attempts

    async def generate_grounded_answer(
        self, *, question: str, context_block: str, allowed_chunk_ids: frozenset[UUID]
    ) -> LLMResult:
        try:
            result = await self._generate(question=question, context_block=context_block)
        except LLMTimeoutError:
            llm_calls_total.labels(model=self._model, outcome="timeout").inc()
            raise
        except LLMContentFilteredError:
            llm_calls_total.labels(model=self._model, outcome="content_filtered").inc()
            raise
        except LLMInvalidOutputError:
            llm_calls_total.labels(model=self._model, outcome="invalid_output").inc()
            raise
        except LLMProviderError:
            llm_calls_total.labels(model=self._model, outcome="provider_error").inc()
            raise

        llm_calls_total.labels(model=self._model, outcome="success").inc()
        llm_latency_seconds.labels(model=self._model).observe(result.latency_ms / 1000)
        llm_tokens_total.labels(model=self._model, direction="prompt").inc(
            result.usage.prompt_tokens
        )
        llm_tokens_total.labels(model=self._model, direction="completion").inc(
            result.usage.completion_tokens
        )
        if result.repair_used:  # LLM-053
            llm_repair_total.labels(model=self._model).inc()
        return result

    async def _generate(self, *, question: str, context_block: str) -> LLMResult:
        messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"CONTEXT\n{context_block}\n\nQUESTION\n{question}"},
        ]

        started_at = time.monotonic()
        completion: ParsedChatCompletion[GroundedAnswerModel] | None
        try:
            completion = await self._call_with_transport_retry(messages)
        except LengthFinishReasonError:
            completion = None
        except ContentFilterFinishReasonError as exc:
            raise LLMContentFilteredError(str(exc)) from exc

        parsed = completion.choices[0].message.parsed if completion is not None else None
        repair_used = False

        if parsed is None:
            # LLM-050: exactly one repair attempt, structural feedback only.
            repair_used = True
            repair_messages: list[ChatCompletionMessageParam] = [
                *messages,
                {"role": "user", "content": _REPAIR_MESSAGE},
            ]
            try:
                completion = await self._call_with_transport_retry(repair_messages)
            except LengthFinishReasonError as exc:
                raise LLMInvalidOutputError(str(exc)) from exc
            except ContentFilterFinishReasonError as exc:
                raise LLMContentFilteredError(str(exc)) from exc
            parsed = completion.choices[0].message.parsed
            if parsed is None:
                raise LLMInvalidOutputError(  # LLM-052: no third attempt.
                    "Repair attempt did not yield a parsed response "
                    f"(refusal={completion.choices[0].message.refusal!r})."
                )

        assert completion is not None  # every path above either raises or reassigns it
        latency_ms = int((time.monotonic() - started_at) * 1000)
        usage = completion.usage
        return LLMResult(
            model=completion.model,
            raw_json=completion.choices[0].message.content or "",
            parsed=parsed,
            usage=LLMUsage(
                prompt_tokens=usage.prompt_tokens if usage else 0,
                completion_tokens=usage.completion_tokens if usage else 0,
                total_tokens=usage.total_tokens if usage else 0,
            ),
            latency_ms=latency_ms,
            finish_reason=completion.choices[0].finish_reason,
            repair_used=repair_used,
        )

    async def _call_with_transport_retry(
        self, messages: list[ChatCompletionMessageParam]
    ) -> ParsedChatCompletion[GroundedAnswerModel]:
        for attempt in range(1, self._max_attempts + 1):
            try:
                return await self._client.chat.completions.parse(
                    model=self._model,
                    messages=messages,
                    response_format=GroundedAnswerModel,
                    temperature=self._temperature,
                    top_p=1.0,
                    seed=self._seed,
                    max_completion_tokens=self._max_output_tokens,
                )
            except (LengthFinishReasonError, ContentFilterFinishReasonError):
                raise  # not a transport failure — handled by the caller, never retried here.
            except APIStatusError as exc:
                self._reraise_if_exhausted(
                    exc,
                    retryable=exc.status_code in _RETRYABLE_STATUS_CODES,
                    attempt=attempt,
                    on_exhaustion=LLMProviderError,
                )
            except APITimeoutError as exc:
                # Caught ahead of APIConnectionError (its own superclass) so an exhausted
                # timeout maps to 504, not 502 — mirrors OpenAIEmbeddingClient.
                self._reraise_if_exhausted(
                    exc, retryable=True, attempt=attempt, on_exhaustion=LLMTimeoutError
                )
            except APIConnectionError as exc:
                self._reraise_if_exhausted(
                    exc, retryable=True, attempt=attempt, on_exhaustion=LLMProviderError
                )

            await asyncio.sleep(self._backoff_seconds(attempt))

        raise AssertionError("unreachable: loop always returns or raises")

    def _reraise_if_exhausted(
        self, exc: Exception, *, retryable: bool, attempt: int, on_exhaustion: type[Exception]
    ) -> None:
        if not retryable or attempt == self._max_attempts:
            raise on_exhaustion(str(exc)) from exc

    def _backoff_seconds(self, attempt: int) -> float:
        # LLM_SPEC.md §9.1: 1 s / 4 s, +/-20% jitter — same base*4^n shape as
        # OpenAIEmbeddingClient/ingestion_service's job-level backoff.
        base = float(4 ** (attempt - 1))
        return base + base * random.uniform(-0.2, 0.2)
