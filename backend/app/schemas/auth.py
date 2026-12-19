"""Authentication request and response schemas."""

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=72)


class SessionResponse(BaseModel):
    username: str
    authenticated: bool = True
    access_token: str
    token_type: str = "bearer"
    expires_in: int
