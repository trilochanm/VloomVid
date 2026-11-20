from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr = Field(
        ...,
        description="User email address.",
    )

    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="User password.",
    )


class RegisterResponse(BaseModel):
    id: str
    email: EmailStr
    is_active: bool
    created_at: datetime


class LoginRequest(BaseModel):
    email: EmailStr = Field(
        ...,
        description="User email address.",
    )

    password: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="User password.",
    )


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetRequestResponse(BaseModel):
    message: str


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(
        ...,
        min_length=1,
        max_length=2048,
    )
    new_password: str = Field(
        ...,
        min_length=8,
        max_length=128,
    )


class PasswordResetConfirmResponse(BaseModel):
    message: str


class OAuthLoginRequest(BaseModel):
    id_token: str = Field(
        ...,
        min_length=1,
        description="Provider identity / ID token.",
    )
    nonce: str | None = Field(
        default=None,
        description="Optional client nonce used during authorization.",
    )


class OAuthLinkRequest(BaseModel):
    provider: Literal["google", "apple"] = Field(
        ...,
        description="Provider name to link.",
    )
    id_token: str = Field(
        ...,
        min_length=1,
        description="Provider identity / ID token.",
    )
    nonce: str | None = Field(
        default=None,
        description="Optional client nonce used during authorization.",
    )


class OAuthProviderInfoResponse(BaseModel):
    google_enabled: bool
    google_client_id: str | None = None
    apple_enabled: bool
    apple_client_id: str | None = None


class OAuthLinkedAccountResponse(BaseModel):
    provider: str
    email: str | None = None
    created_at: datetime

class UserProfileResponse(BaseModel):
    id: str
    email: EmailStr
    is_active: bool
    has_password: bool
    created_at: datetime
    oauth_providers: list[str] = Field(default_factory=list)


class ChangePasswordRequest(BaseModel):
    current_password: str | None = Field(
        default=None,
        description="Current account password. Required if the user has a password set.",
    )
    new_password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="New password (minimum 8 characters).",
    )


class ChangePasswordResponse(BaseModel):
    message: str
    status: str = "success"


class DeleteAccountRequest(BaseModel):
    password: str | None = Field(
        default=None,
        description="Current account password. Required for password-authenticated accounts.",
    )
    confirmation_phrase: str | None = Field(
        default=None,
        description="Explicit confirmation phrase ('DELETE MY ACCOUNT'). Required for OAuth-only accounts without a password.",
    )


class DeleteAccountResponse(BaseModel):
    message: str
    status: str = "success"

