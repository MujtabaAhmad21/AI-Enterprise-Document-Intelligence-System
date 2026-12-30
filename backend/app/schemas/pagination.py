"""Keyset pagination. SCHEMA_CONTRACT.md §9, API-G08."""

from typing import Generic, TypeVar

from pydantic import Field

from app.schemas.base import APIModel

T = TypeVar("T")


class Page(APIModel, Generic[T]):
    items: list[T]
    next_cursor: str | None
    has_more: bool
    limit: int = Field(ge=1, le=100)
