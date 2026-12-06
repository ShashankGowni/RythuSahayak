from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database.connection import Base


class Application(Base):

    __tablename__ = "applications"

    id = Column(Integer, primary_key=True, index=True)
    farmer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    farmer_name = Column(String, nullable=False)
    village = Column(String, nullable=False)
    district = Column(String, nullable=False, index=True)
    seed_type = Column(String, nullable=False)
    quantity = Column(Integer, nullable=False)
    status = Column(String, default="SUBMITTED", nullable=False, index=True)
    remarks = Column(Text, nullable=True)
    return_reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    farmer = relationship("User", back_populates="applications")
    documents = relationship("Document", back_populates="application")
