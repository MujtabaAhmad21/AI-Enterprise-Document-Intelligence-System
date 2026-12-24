"""Base Pydantic v2 model configuration. SCHEMA_CONTRACT.md §1."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
)


class APIModel(BaseModel):
    """Base for every request and response model. SC-001..SC-003."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        populate_by_name=True,
        ser_json_timedelta="float",
        validate_default=True,
    )


class ORMModel(APIModel):
    """Response models constructed from SQLAlchemy rows."""

    model_config = ConfigDict(**APIModel.model_config, from_attributes=True)


# SCHEMA_CONTRACT.md §1.1 — shared annotated types
Score4 = Annotated[Decimal, Field(ge=-1, le=1, decimal_places=4)]
Unit4 = Annotated[Decimal, Field(ge=0, le=1, decimal_places=4)]


def _serialize_utc_z(dt: datetime) -> str:
    """SC-005 / API-G06: UTC datetimes serialise with a 'Z' suffix, not '+00:00'."""
    return dt.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


UTCDatetime = Annotated[
    AwareDatetime, PlainSerializer(_serialize_utc_z, return_type=str, when_used="json")
]
NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
MAX_QUESTION_CHARS = 2000
QuestionStr = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS)
]
FilenameStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]

__all__ = [
    "APIModel",
    "ORMModel",
    "Score4",
    "Unit4",
    "UTCDatetime",
    "NonEmptyStr",
    "MAX_QUESTION_CHARS",
    "QuestionStr",
    "FilenameStr",
    "Sha256Hex",
]
