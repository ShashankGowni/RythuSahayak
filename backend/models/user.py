from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database.connection import Base


class User(Base):

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    role = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)

    # Authentication / identity
    email_verified = Column(Boolean, default=False, nullable=False)
    # Optional contact number (used by officers in assisted mode).
    phone_number = Column(String, nullable=True)
    verification_token_hash = Column(String, nullable=True)
    verification_expires_at = Column(DateTime(timezone=True), nullable=True)
    reset_token_hash = Column(String, nullable=True)
    reset_expires_at = Column(DateTime(timezone=True), nullable=True)
    failed_login_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    token_version = Column(Integer, default=0, nullable=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True)

    # Officer access request (maker-checker): a farmer with a government email
    # requests a role; an admin must approve it. The role is never self-granted.
    officer_request_status = Column(String, default="NONE", nullable=False)
    officer_requested_role = Column(String, nullable=True)
    employee_id = Column(String, nullable=True)
    department = Column(String, nullable=True)
    officer_request_note = Column(Text, nullable=True)
    officer_requested_at = Column(DateTime(timezone=True), nullable=True)
    officer_reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    officer_reviewed_at = Column(DateTime(timezone=True), nullable=True)

    @property
    def officer_email_eligible(self) -> bool:
        """True when the email domain is accepted for officer access."""
        from app.core.config import settings

        email = (self.email or "").lower()
        domain = email.rsplit("@", 1)[-1] if "@" in email else ""
        return any(
            domain == d or domain.endswith("." + d)
            for d in settings.gov_email_domains_list
        )

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    applications = relationship("Application", back_populates="farmer")
    documents = relationship("Document", back_populates="uploader")
