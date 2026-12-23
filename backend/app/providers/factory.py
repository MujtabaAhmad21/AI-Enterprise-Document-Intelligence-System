"""Builds the configured EmbeddingClient/LLMClient. Mirrors `storage/factory.py`'s shape —
there is only one provider implementation of each (ADR-005), so there is no backend switch
here, just wiring Settings into the constructor.
"""

from functools import lru_cache

from app.config import settings
from app.providers.base import EmbeddingClient, LLMClient
from app.providers.openai_embedding_client import OpenAIEmbeddingClient
from app.providers.openai_llm_client import OpenAILLMClient


@lru_cache(maxsize=1)
def get_embedding_client() -> EmbeddingClient:
    return OpenAIEmbeddingClient(
        api_key=settings.openai_api_key.get_secret_value(),
        model=settings.embedding_model,
        dimension=settings.embedding_dim,
        timeout_seconds=settings.embedding_timeout_seconds,
        max_attempts=settings.embedding_max_retries,
        base_url=settings.openai_base_url,
    )


@lru_cache(maxsize=1)
def get_llm_client() -> LLMClient:
    return OpenAILLMClient(
        api_key=settings.openai_api_key.get_secret_value(),
        model=settings.llm_model,
        temperature=settings.llm_temperature,
        seed=settings.llm_seed,
        max_output_tokens=settings.llm_max_output_tokens,
        timeout_seconds=settings.llm_timeout_seconds,
        max_attempts=settings.llm_max_retries + 1,
        base_url=settings.openai_base_url,
    )


@lru_cache(maxsize=1)
def get_llm_escalation_client() -> LLMClient:
    """ADR-019's fallback model, used by `answer_service` only when cross-document conflict
    is detected in retrieval. Same settings as `get_llm_client` besides `model` — there is no
    separate escalation-specific tuning yet."""
    return OpenAILLMClient(
        api_key=settings.openai_api_key.get_secret_value(),
        model=settings.llm_conflict_escalation_model,
        temperature=settings.llm_temperature,
        seed=settings.llm_seed,
        max_output_tokens=settings.llm_max_output_tokens,
        timeout_seconds=settings.llm_timeout_seconds,
        max_attempts=settings.llm_max_retries + 1,
        base_url=settings.openai_base_url,
    )
