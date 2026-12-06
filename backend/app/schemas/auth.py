import re
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


def _check_password(value: str) -> str:
    if not re.search(r"[a-zA-Z]", value) or not re.search(r"\d", value):
        raise ValueError("Password must contain at least one letter and one digit")
    return value


class MessageResponse(BaseModel):
    message: str
    # Populated only when DEMO_MODE=true (no email/SMS provider configured).
    dev_token: Optional[str] = None
    dev_otp: Optional[str] = None


class RegisterResponse(BaseModel):
    """User details plus optional demo-only verification helpers."""

    id: int
    full_name: str
    email: str
    role: str
    is_active: bool
    email_verified: bool = False
    phone_number: Optional[str] = None
    phone_verified: bool = False
    message: Optional[str] = None
    dev_otp: Optional[str] = None
    dev_token: Optional[str] = None


class PublicPhoneVerifyRequest(BaseModel):
    email: EmailStr
    otp: str = Field(min_length=6, max_length=6)

    @field_validator("otp")
    @classmethod
    def numeric_otp(cls, value: str) -> str:
        if not value.isdigit():
            raise ValueError("OTP must be 6 digits")
        return value


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_complexity(cls, value: str) -> str:
        return _check_password(value)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10)


class PhoneUpdateRequest(BaseModel):
    phone_number: str = Field(min_length=10, max_length=20)

    @field_validator("phone_number")
    @classmethod
    def valid_phone(cls, value: str) -> str:
        cleaned = re.sub(r"[\s-]", "", value)
        if not re.fullmatch(r"\+?\d{10,15}", cleaned):
            raise ValueError("Enter a valid phone number with 10-15 digits")
        return cleaned


OFFICER_ROLES = ("FIELD_OFFICER", "AGRICULTURE_OFFICER")


class OfficerAccessRequest(BaseModel):
    requested_role: str
    employee_id: str = Field(min_length=2, max_length=50)
    department: str = Field(min_length=2, max_length=100)

    @field_validator("requested_role")
    @classmethod
    def valid_role(cls, value: str) -> str:
        if value not in OFFICER_ROLES:
            raise ValueError(f"Role must be one of: {', '.join(OFFICER_ROLES)}")
        return value


class OfficerAccessDecision(BaseModel):
    reason: Optional[str] = None


class OfficerRequestOut(BaseModel):
    user_id: int
    full_name: str
    email: str
    requested_role: Optional[str] = None
    employee_id: Optional[str] = None
    department: Optional[str] = None
    status: str
    note: Optional[str] = None
    requested_at: Optional[datetime] = None
    email_verified: bool = False

    model_config = ConfigDict(from_attributes=True)


class PhoneVerifyRequest(BaseModel):
    otp: str = Field(min_length=6, max_length=6)

    @field_validator("otp")
    @classmethod
    def numeric_otp(cls, value: str) -> str:
        if not value.isdigit():
            raise ValueError("OTP must be 6 digits")
        return value
