import re
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


def _check_password(value: str) -> str:
    if not re.search(r"[a-zA-Z]", value) or not re.search(r"\d", value):
        raise ValueError("Password must contain at least one letter and one digit")
    return value


class MessageResponse(BaseModel):
    message: str
    # Populated only when DEMO_MODE=true (no email/SMS provider configured).
    dev_token: Optional[str] = None
    dev_otp: Optional[str] = None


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


class PhoneVerifyRequest(BaseModel):
    otp: str = Field(min_length=6, max_length=6)

    @field_validator("otp")
    @classmethod
    def numeric_otp(cls, value: str) -> str:
        if not value.isdigit():
            raise ValueError("OTP must be 6 digits")
        return value
