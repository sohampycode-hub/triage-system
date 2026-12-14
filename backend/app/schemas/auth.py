from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class BootstrapAdminRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=72)
    bootstrap_token: str | None = Field(default=None, max_length=256)


class CreateStaffUserRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=72)
    role: str = Field(..., min_length=2, max_length=32)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=72)


class TotpCodeRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=8)


class DisableMfaRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=72)
    code: str = Field(..., min_length=6, max_length=8)


class StaffUserResponse(BaseModel):
    id: UUID
    email: EmailStr
    role: str
    mfa_enabled: bool
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class LoginResponse(BaseModel):
    message: str
    mfa_required: bool = False
    user: StaffUserResponse | None = None


class MfaSetupResponse(BaseModel):
    secret: str
    provisioning_uri: str
    message: str