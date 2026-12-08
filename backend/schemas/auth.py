from datetime import datetime

from pydantic import EmailStr, Field, field_validator

from backend.domain.models import Role
from backend.schemas.common import ApiModel


class RegisterRequest(ApiModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=60)

    @field_validator("display_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Display name is required")
        return v


class LoginRequest(ApiModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(ApiModel):
    refresh_token: str = Field(min_length=20, max_length=200)


class ChangePasswordRequest(ApiModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class UserOut(ApiModel):
    id: str
    email: str
    display_name: str
    role: Role
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class TokenPair(ApiModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    refresh_token: str = Field(description="Single use. Each refresh returns a new one; reusing an old one revokes the session.")
    refresh_expires_at: datetime
    user: UserOut


class UserUpdate(ApiModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=60)
    role: Role | None = None
    is_active: bool | None = None
