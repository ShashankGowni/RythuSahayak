from pydantic import BaseModel, Field, ConfigDict
from datetime import datetime
from typing import Optional


class DocumentCreate(BaseModel):
    application_id: int
    document_type: str = Field(min_length=2, max_length=50)
    description: Optional[str] = Field(default=None, max_length=500)


class DocumentOut(BaseModel):
    id: int
    application_id: int
    original_filename: str
    stored_filename: str
    file_path: str
    file_type: str
    file_size: int
    document_type: str
    description: Optional[str] = None
    uploaded_at: Optional[datetime] = None
    uploaded_by: Optional[int] = None
    # AI-assisted processing (advisory only)
    ai_status: Optional[str] = None
    ai_confidence: Optional[int] = None
    ai_remarks: Optional[str] = None
    ai_processed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class DocumentVerification(BaseModel):
    document_id: int
    is_valid: bool
    ai_confidence: Optional[float] = Field(default=None, ge=0, le=100)
    ai_remarks: Optional[str] = Field(default=None, max_length=1000)
    officer_remarks: Optional[str] = Field(default=None, max_length=1000)
