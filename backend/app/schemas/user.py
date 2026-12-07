from pydantic import BaseModel, EmailStr, Field, field_validator, ConfigDict
from datetime import datetime
from typing import Optional
import re

APPROVED_ROLES = {"FARMER", "FIELD_OFFICER", "AGRICULTURE_OFFICER", "ADMIN"}


class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def password_complexity(cls, value: str) -> str:
        if not re.search(r"[a-zA-Z]", value) or not re.search(r"\d", value):
            raise ValueError("Password must contain at least one letter and one digit")
        return value


class UserOut(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    is_active: bool
    email_verified: bool = False
    phone_number: Optional[str] = None
    officer_request_status: str = "NONE"
    officer_email_eligible: bool = False
    officer_requested_role: Optional[str] = None
    employee_id: Optional[str] = None
    department: Optional[str] = None
    officer_request_note: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    email: Optional[EmailStr] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)
    role: Optional[str] = Field(default=None)
    is_active: Optional[bool] = None

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in APPROVED_ROLES:
            raise ValueError(f"Role must be one of: {', '.join(sorted(APPROVED_ROLES))}")
        return value

    @field_validator("password")
    @classmethod
    def password_complexity(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            if not re.search(r"[a-zA-Z]", value) or not re.search(r"\d", value):
                raise ValueError("Password must contain at least one letter and one digit")
        return value
