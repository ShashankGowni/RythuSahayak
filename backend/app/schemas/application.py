from pydantic import BaseModel, Field, ConfigDict
from datetime import datetime
from enum import Enum
from typing import Optional


class ApplicationStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    VERIFIED = "VERIFIED"
    APPROVED = "APPROVED"
    COMPLETED = "COMPLETED"
    RETURNED = "RETURNED"
    REJECTED = "REJECTED"


class ApplicationCreate(BaseModel):
    farmer_name: str = Field(min_length=2)
    village: str
    district: str
    seed_type: str
    quantity: int = Field(gt=0)
    # Only honoured when an officer creates the application on a farmer's behalf.
    farmer_id: Optional[int] = None
    # Used by officers to find (by phone) or create the farmer account.
    farmer_phone: Optional[str] = None
    farmer_email: Optional[str] = None


class ApplicationUpdate(BaseModel):
    farmer_name: Optional[str] = Field(default=None, min_length=2)
    village: Optional[str] = None
    district: Optional[str] = None
    seed_type: Optional[str] = None
    quantity: Optional[int] = Field(default=None, gt=0)


class ApplicationOut(BaseModel):
    id: int
    farmer_id: int
    farmer_name: str
    village: str
    district: str
    seed_type: str
    quantity: int
    status: str
    remarks: Optional[str] = None
    return_reason: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ApplicationStatusUpdate(BaseModel):
    status: ApplicationStatus
    remarks: Optional[str] = None
    return_reason: Optional[str] = None
