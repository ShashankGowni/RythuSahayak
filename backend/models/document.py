from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database.connection import Base


class Document(Base):

    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    application_id = Column(
        Integer, ForeignKey("applications.id"), nullable=False, index=True
    )
    original_filename = Column(String, nullable=False)
    stored_filename = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    file_type = Column(String, nullable=False)
    file_size = Column(Integer, nullable=False)
    document_type = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    # AI-assisted document processing (advisory only; officer makes final decision)
    ai_status = Column(String, nullable=True)        # e.g. "PROCESSED", "REVIEW_NEEDED"
    ai_confidence = Column(Integer, nullable=True)   # 0-100 advisory score
    ai_remarks = Column(Text, nullable=True)
    ai_processed_at = Column(DateTime(timezone=True), nullable=True)

    application = relationship("Application", back_populates="documents")
    uploader = relationship("User", back_populates="documents")
