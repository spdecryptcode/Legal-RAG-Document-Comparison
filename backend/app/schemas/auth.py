"""Authentication schemas."""

from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    """Request to create a new user."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)


class UserLogin(BaseModel):
    """Login credentials."""

    email: EmailStr
    password: str


class UserResponse(BaseModel):
    """User data returned in responses."""

    model_config = {"from_attributes": True}

    id: str
    email: str
    full_name: str
    is_active: bool
    created_at: str


class TokenPair(BaseModel):
    """JWT access + refresh token pair."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Access token expiry in seconds")


class TokenRefresh(BaseModel):
    """Request to refresh an access token."""

    refresh_token: str


class PasswordChange(BaseModel):
    """Request to change password."""

    current_password: str
    new_password: str = Field(min_length=8, max_length=128)
