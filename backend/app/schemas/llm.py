"""LLM boundary schemas. SCHEMA_CONTRACT.md §7, LLM_SPEC.md §7.

**Not API models.** These exist solely to validate what comes back from the provider, before
any of it is trusted — hence plain `BaseModel`, not `APIModel` (SCHEMA_CONTRACT.md §7's own
words: "These models are not API models"). `GroundedAnswerModel.model_json_schema()` is sent
to the provider as the strict structured-output schema (LLM-047/SC-020): one definition
constrains generation and validates the result, so divergence is impossible by construction.
"""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class LLMCitation(BaseModel):
    """One citation as proposed by the model. `chunk_id` is a claim, not a fact — validated
    against the assembled context by `CitationValidator` (CIT-004), never trusted here."""

    model_config = ConfigDict(extra="forbid")
    chunk_id: UUID = Field(description="MUST be an id attribute present in the supplied CONTEXT.")
    quoted_span: str = Field(
        min_length=1, max_length=500, description="Verbatim text copied from that chunk."
    )


class LLMClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(
        min_length=1,
        max_length=2000,
        description="One factual statement, fully supported by its citations.",
    )
    citations: list[LLMCitation] = Field(min_length=1, max_length=5)


class GroundedAnswerModel(BaseModel):
    """The complete structured output contract. LLM_SPEC.md §7."""

    model_config = ConfigDict(extra="forbid")
    answerable: bool = Field(
        description="False if the supplied passages do not support an answer."
    )
    claims: list[LLMClaim] = Field(default_factory=list, max_length=20)
