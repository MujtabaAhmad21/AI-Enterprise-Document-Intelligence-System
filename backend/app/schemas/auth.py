"""Auth & user wire schemas. SCHEMA_CONTRACT.md §8."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import EmailStr, Field, StringConstraints

from app.schemas.base import APIModel, ORMModel, UTCDatetime
from app.schemas.enums import UserRole


class LoginRequest(APIModel):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=8, max_length=256)]


class UserResponse(ORMModel):
    id: UUID
    email: EmailStr
    role: UserRole
    is_active: bool
    created_at: UTCDatetime


class TokenResponse(APIModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(gt=0)
    user: UserResponse
