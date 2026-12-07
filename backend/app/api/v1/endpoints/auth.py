import json
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_active_user
from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    generate_otp,
    generate_secure_token,
    hash_password,
    hash_secure_token,
    verify_password,
    verify_token,
)
from app.schemas.auth import (
    ForgotPasswordRequest,
    MessageResponse,
    OfficerAccessRequest,
    PhoneUpdateRequest,
    PhoneVerifyRequest,
    PublicPhoneVerifyRequest,
    RegisterResponse,
    ResetPasswordRequest,
    VerifyEmailRequest,
)
from app.schemas.token import Token, RefreshRequest
from app.schemas.user import UserCreate, UserOut
from app.services.mailer import send_email
from app.services.sms import send_sms
from models.audit import AuditLog
from models.user import User

router = APIRouter()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: Optional[datetime]) -> Optional[datetime]:
    """SQLite returns naive datetimes; normalise before comparing."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _issue_email_verification(db: Session, user: User) -> str:
    token = generate_secure_token()
    user.verification_token_hash = hash_secure_token(token)
    user.verification_expires_at = _now() + timedelta(
        minutes=settings.EMAIL_TOKEN_EXPIRE_MINUTES
    )
    db.commit()
    link = f"{settings.FRONTEND_BASE_URL}/#/verify-email/{token}"
    send_email(
        user.email,
        "Verify your RythuSahayak email",
        (
            f"Hello {user.full_name},\n\n"
            f"Please verify your email address by opening this link:\n{link}\n\n"
            f"The link expires in {settings.EMAIL_TOKEN_EXPIRE_MINUTES} minutes.\n\n"
            "RythuSahayak"
        ),
    )
    return token


def _issue_password_reset(db: Session, user: User) -> str:
    token = generate_secure_token()
    user.reset_token_hash = hash_secure_token(token)
    user.reset_expires_at = _now() + timedelta(
        minutes=settings.RESET_TOKEN_EXPIRE_MINUTES
    )
    db.commit()
    link = f"{settings.FRONTEND_BASE_URL}/#/reset-password/{token}"
    send_email(
        user.email,
        "Reset your RythuSahayak password",
        (
            f"Hello {user.full_name},\n\n"
            f"A password reset was requested for your account.\n{link}\n\n"
            f"The link expires in {settings.RESET_TOKEN_EXPIRE_MINUTES} minutes. "
            "If you did not request this, you can ignore this email.\n\n"
            "RythuSahayak"
        ),
    )
    return token


def _issue_phone_otp(db: Session, user: User) -> str:
    otp = generate_otp()
    user.phone_otp_hash = hash_secure_token(otp)
    user.phone_otp_expires_at = _now() + timedelta(
        minutes=settings.PHONE_OTP_EXPIRE_MINUTES
    )
    db.commit()
    send_sms(
        user.phone_number or "",
        (
            f"Your RythuSahayak verification code is {otp}. "
            f"It expires in {settings.PHONE_OTP_EXPIRE_MINUTES} minutes."
        ),
    )
    return otp


@router.post(
    "/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED
)
def register_user(user_data: UserCreate, db: Session = Depends(get_db)):
    email = user_data.email.strip().lower()
    existing_user = (
        db.query(User).filter(func.lower(User.email) == email).first()
    )
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    new_user = User(
        full_name=user_data.full_name,
        email=email,
        hashed_password=hash_password(user_data.password),
        role="FARMER",
        email_verified=False,
        phone_number=user_data.phone_number,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    verification_token = _issue_email_verification(db, new_user)
    otp = _issue_phone_otp(db, new_user) if new_user.phone_number else None

    return RegisterResponse(
        id=new_user.id,
        full_name=new_user.full_name,
        email=new_user.email,
        role=new_user.role,
        is_active=new_user.is_active,
        email_verified=new_user.email_verified,
        phone_number=new_user.phone_number,
        phone_verified=new_user.phone_verified,
        message=(
            "Account created. Verify your email and phone to finish."
            if otp
            else "Account created. Verify your email to finish."
        ),
        dev_otp=otp if settings.DEMO_MODE else None,
        dev_token=verification_token if settings.DEMO_MODE else None,
    )


@router.post("/verify-phone", response_model=MessageResponse)
def verify_phone_public(
    payload: PublicPhoneVerifyRequest, db: Session = Depends(get_db)
):
    """Verify the phone number entered during registration (before login)."""
    email = payload.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == email).first()
    if (
        not user
        or not user.phone_otp_hash
        or not user.phone_otp_expires_at
        or _aware(user.phone_otp_expires_at) < _now()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP expired or not requested. Please request a new one.",
        )
    if hash_secure_token(payload.otp) != user.phone_otp_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP"
        )
    user.phone_verified = True
    user.phone_otp_hash = None
    user.phone_otp_expires_at = None
    db.commit()
    return MessageResponse(message="Phone number verified successfully.")


@router.post("/login", response_model=Token)
def login_user(
    form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)
):
    email = (form_data.username or "").strip().lower()
    user = db.query(User).filter(func.lower(User.email) == email).first()
    now = _now()

    if user and user.locked_until and _aware(user.locked_until) > now:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Account temporarily locked after too many failed attempts. Try again later.",
        )

    if not user or not verify_password(form_data.password, user.hashed_password):
        if user and user.is_active:
            user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
            if user.failed_login_attempts >= settings.MAX_LOGIN_ATTEMPTS:
                user.locked_until = now + timedelta(
                    minutes=settings.LOGIN_LOCKOUT_MINUTES
                )
                user.failed_login_attempts = 0
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Inactive user"
        )
    if settings.REQUIRE_EMAIL_VERIFICATION and not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email before logging in.",
        )
    if settings.REQUIRE_PHONE_VERIFICATION and not user.phone_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your phone number before logging in.",
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    db.commit()

    token_data = {"sub": str(user.id), "role": user.role, "ver": user.token_version}
    return {
        "access_token": create_access_token(data=token_data),
        "refresh_token": create_refresh_token(
            data={"sub": str(user.id), "ver": user.token_version}
        ),
        "token_type": "bearer",
    }


@router.post("/refresh", response_model=Token)
def refresh_token(request: RefreshRequest, db: Session = Depends(get_db)):
    payload = verify_token(request.refresh_token)
    if payload is None or payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )
    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    if payload.get("ver", 0) != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please log in again.",
        )

    token_data = {"sub": str(user.id), "role": user.role, "ver": user.token_version}
    return {
        "access_token": create_access_token(data=token_data),
        "refresh_token": create_refresh_token(
            data={"sub": str(user.id), "ver": user.token_version}
        ),
        "token_type": "bearer",
    }


@router.get("/me", response_model=UserOut)
def get_current_user_info(current_user: User = Depends(get_current_active_user)):
    return current_user


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    user = (
        db.query(User)
        .filter(User.verification_token_hash == hash_secure_token(payload.token))
        .first()
    )
    if (
        not user
        or not user.verification_expires_at
        or _aware(user.verification_expires_at) < _now()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification link",
        )
    user.email_verified = True
    user.verification_token_hash = None
    user.verification_expires_at = None
    db.commit()
    return MessageResponse(message="Email verified successfully. You can now log in.")


@router.post("/resend-verification", response_model=MessageResponse)
def resend_verification(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if current_user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email is already verified",
        )
    token = _issue_email_verification(db, current_user)
    return MessageResponse(
        message="Verification email sent.",
        dev_token=token if settings.DEMO_MODE else None,
    )


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == email).first()
    dev_token = _issue_password_reset(db, user) if user else None
    return MessageResponse(
        message="If that email is registered, a password reset link has been sent.",
        dev_token=dev_token if settings.DEMO_MODE else None,
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    user = (
        db.query(User)
        .filter(User.reset_token_hash == hash_secure_token(payload.token))
        .first()
    )
    if not user or not user.reset_expires_at or _aware(user.reset_expires_at) < _now():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset link",
        )
    user.hashed_password = hash_password(payload.new_password)
    user.reset_token_hash = None
    user.reset_expires_at = None
    user.token_version = (user.token_version or 0) + 1
    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()
    return MessageResponse(
        message="Password reset successfully. Please log in with your new password."
    )


def _is_gov_email(email: str) -> bool:
    email = (email or "").lower()
    domain = email.rsplit("@", 1)[-1] if "@" in email else ""
    return any(
        domain == d or domain.endswith("." + d)
        for d in settings.gov_email_domains_list
    )


@router.post("/officer-access-request", response_model=MessageResponse)
def request_officer_access(
    payload: OfficerAccessRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """A farmer with a verified government email can request an officer role.

    The role is never granted immediately: an admin must approve it.
    """
    if current_user.role != "FARMER":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only farmer accounts can request officer access",
        )
    if not current_user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verify your email address before requesting officer access",
        )
    if not _is_gov_email(current_user.email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Officer access requires a government email address "
                f"({', '.join(settings.gov_email_domains_list)}). "
                "Register or update your account with your official email."
            ),
        )
    if current_user.officer_request_status == "PENDING":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your officer access request is already pending approval",
        )

    current_user.officer_request_status = "PENDING"
    current_user.officer_requested_role = payload.requested_role
    current_user.employee_id = payload.employee_id
    current_user.department = payload.department
    current_user.officer_request_note = None
    current_user.officer_requested_at = _now()
    db.commit()
    db.add(
        AuditLog(
            user_id=current_user.id,
            action="OFFICER_ACCESS_REQUEST",
            entity_type="User",
            entity_id=current_user.id,
            new_values=json.dumps(
                {
                    "requested_role": payload.requested_role,
                    "employee_id": payload.employee_id,
                    "department": payload.department,
                    "email": current_user.email,
                }
            ),
        )
    )
    db.commit()
    return MessageResponse(
        message="Request submitted. An administrator will verify your details and approve it."
    )


@router.put("/me/phone", response_model=MessageResponse)
def update_phone(
    payload: PhoneUpdateRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    current_user.phone_number = payload.phone_number
    current_user.phone_verified = False
    otp = _issue_phone_otp(db, current_user)
    return MessageResponse(
        message="OTP sent to your phone number.",
        dev_otp=otp if settings.DEMO_MODE else None,
    )


@router.post("/me/phone/verify", response_model=MessageResponse)
def verify_phone(
    payload: PhoneVerifyRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if not current_user.phone_number:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Add a phone number first",
        )
    if (
        not current_user.phone_otp_hash
        or not current_user.phone_otp_expires_at
        or _aware(current_user.phone_otp_expires_at) < _now()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP expired. Please request a new one.",
        )
    if hash_secure_token(payload.otp) != current_user.phone_otp_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP"
        )
    current_user.phone_verified = True
    current_user.phone_otp_hash = None
    current_user.phone_otp_expires_at = None
    db.commit()
    return MessageResponse(message="Phone number verified successfully.")
