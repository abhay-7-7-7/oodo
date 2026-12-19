from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.core.types import ORMModel


class StaffLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class OTPRequest(BaseModel):
    phone: str = Field(min_length=8, max_length=20)


class OTPRequestResponse(BaseModel):
    phone: str
    sent: bool
    message: str


class OTPVerifyRequest(BaseModel):
    phone: str = Field(min_length=8, max_length=20)
    otp: str = Field(min_length=4, max_length=10)


class UserOut(ORMModel):
    id: UUID
    role: str
    name: str
    phone: str
    email: str | None
    language: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
