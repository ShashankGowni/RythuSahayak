import re
import secrets
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.core.security import hash_password

from app.api.deps import (
    get_db,
    get_current_active_user,
    require_farmer,
    require_field_officer,
    require_agriculture_officer,
    require_admin,
    require_officer,
)
from app.schemas.application import (
    ApplicationCreate,
    ApplicationOut,
    ApplicationUpdate,
    ApplicationStatusUpdate,
    ApplicationStatus,
)
from app.schemas.audit import AuditLogOut
from app.schemas.user import UserOut
from models.user import User
from models.application import Application
from models.audit import AuditLog
from models.document import Document
import json

router = APIRouter()

ALLOWED_TRANSITIONS = {
    "SUBMITTED": ["VERIFIED", "RETURNED", "REJECTED"],
    "VERIFIED": ["APPROVED", "RETURNED", "REJECTED"],
    "APPROVED": ["COMPLETED", "RETURNED", "REJECTED"],
    "RETURNED": ["SUBMITTED"],
    "COMPLETED": [],
    # Admin-only appeal path: a rejected application can be reopened.
    "REJECTED": ["SUBMITTED"],
}

ROLE_ALLOWED_ACTIONS = {
    "FIELD_OFFICER": ["SUBMITTED"],
    "AGRICULTURE_OFFICER": ["VERIFIED"],
    "ADMIN": ["APPROVED", "REJECTED"],
}


def log_audit(
    db: Session,
    user: User | None,
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    old_values: dict | None = None,
    new_values: dict | None = None,
):
    entry = AuditLog(
        user_id=user.id if user else None,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        old_values=json.dumps(old_values) if old_values else None,
        new_values=json.dumps(new_values) if new_values else None,
    )
    db.add(entry)
    db.commit()


def _normalise_phone(phone: Optional[str]) -> Optional[str]:
    if not phone:
        return None
    cleaned = re.sub(r"[\s-]", "", phone.strip())
    return cleaned or None


def _find_or_create_farmer(
    db: Session,
    name: str,
    phone: Optional[str] = None,
    email: Optional[str] = None,
) -> int:
    """Assisted mode: link the application to an existing farmer (matched by
    phone or email) or create the farmer account on the spot."""
    phone = _normalise_phone(phone)
    target = None
    if phone:
        target = (
            db.query(User)
            .filter(User.role == "FARMER", User.phone_number == phone)
            .first()
        )
    if target is None and email:
        target = db.query(User).filter(User.email == email).first()
    if target is not None:
        return target.id

    account_email = email or (
        f"farmer-{phone.lstrip('+')}@rythusahayak.local"
        if phone
        else f"farmer-{secrets.token_hex(4)}@rythusahayak.local"
    )
    existing = db.query(User).filter(User.email == account_email).first()
    if existing is not None:
        return existing.id

    farmer = User(
        full_name=name,
        email=account_email,
        # Unusable random password: the farmer can set one via "forgot password"
        # once a real email is added by an officer or admin.
        hashed_password=hash_password(secrets.token_urlsafe(32)),
        role="FARMER",
        is_active=True,
        phone_number=phone,
    )
    db.add(farmer)
    db.commit()
    db.refresh(farmer)
    return farmer.id


def check_ownership_or_admin(
    application: Application, current_user: User
):
    if current_user.role in ("ADMIN", "FIELD_OFFICER", "AGRICULTURE_OFFICER"):
        return
    if current_user.role == "FARMER" and application.farmer_id == current_user.id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Not authorized to access this application",
    )


@router.get("/farmers", response_model=List[UserOut])
def list_farmers(
    current_user: User = Depends(require_officer),
    db: Session = Depends(get_db),
):
    """Farmers an officer can create/edit applications for (assisted mode)."""
    return (
        db.query(User)
        .filter(User.role == "FARMER", User.is_active.is_(True))
        .order_by(User.full_name.asc())
        .all()
    )


@router.post(
    "", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED
)
def create_application(
    application: ApplicationCreate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Farmers create their own applications; officers can create one on a
    farmer's behalf (assisted mode) when the farmer visits the office."""
    if current_user.role == "FARMER":
        farmer_id = current_user.id
    elif current_user.role != "FIELD_OFFICER":
        # The field officer is the one who meets the farmer in the field.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the field officer can create an application on a farmer's behalf",
        )
    elif application.farmer_id is not None:
        target = db.query(User).filter(User.id == application.farmer_id).first()
        if target is None or target.role != "FARMER":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected user is not a farmer",
            )
        farmer_id = target.id
    else:
        # Assisted mode: find the farmer by phone, or create the account now.
        farmer_id = _find_or_create_farmer(
            db,
            name=application.farmer_name,
            phone=application.farmer_phone,
            email=application.farmer_email,
        )

    new_application = Application(
        farmer_id=farmer_id,
        farmer_name=application.farmer_name,
        village=application.village,
        district=application.district,
        seed_type=application.seed_type,
        quantity=application.quantity,
        status=ApplicationStatus.SUBMITTED,
    )
    db.add(new_application)
    db.commit()
    db.refresh(new_application)

    log_audit(
        db,
        current_user,
        "CREATE",
        "Application",
        entity_id=new_application.id,
        new_values={
            "farmer_id": new_application.farmer_id,
            "farmer_name": new_application.farmer_name,
            "village": new_application.village,
            "district": new_application.district,
            "seed_type": new_application.seed_type,
            "quantity": new_application.quantity,
            "status": new_application.status,
            "created_by_role": current_user.role,
            "assisted": current_user.role != "FARMER",
        },
    )
    return new_application


@router.get("", response_model=List[ApplicationOut])
def get_applications(
    farmer_name: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    district: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    query = db.query(Application)

    if current_user.role == "FARMER":
        query = query.filter(Application.farmer_id == current_user.id)

    if farmer_name:
        query = query.filter(Application.farmer_name.contains(farmer_name))
    if status:
        query = query.filter(Application.status == status)
    if district:
        query = query.filter(Application.district.contains(district))

    return (
        query.order_by(Application.created_at.desc(), Application.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{application_id}", response_model=ApplicationOut)
def get_application(
    application_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    application = (
        db.query(Application).filter(Application.id == application_id).first()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )
    check_ownership_or_admin(application, current_user)
    return application


@router.put("/{application_id}", response_model=ApplicationOut)
def update_application(
    application_id: int,
    application_data: ApplicationUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    application = (
        db.query(Application).filter(Application.id == application_id).first()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )

    # Farmers may only edit their own; officers may correct any application.
    if current_user.role == "FARMER" and application.farmer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this application",
        )

    if application.status not in ("SUBMITTED", "RETURNED"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot update application in its current status",
        )

    old_values = {
        "farmer_name": application.farmer_name,
        "village": application.village,
        "district": application.district,
        "seed_type": application.seed_type,
        "quantity": application.quantity,
    }

    update_data = application_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(application, field, value)

    db.commit()
    db.refresh(application)

    log_audit(
        db,
        current_user,
        "UPDATE",
        "Application",
        entity_id=application.id,
        old_values=old_values,
        new_values=update_data,
    )
    return application


@router.patch(
    "/{application_id}/status", response_model=ApplicationOut
)
def update_application_status(
    application_id: int,
    status_update: ApplicationStatusUpdate,
    current_user: User = Depends(require_officer),
    db: Session = Depends(get_db),
):
    application = (
        db.query(Application).filter(Application.id == application_id).first()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )

    current_status = application.status
    new_status = status_update.status.value

    if new_status not in ALLOWED_TRANSITIONS.get(current_status, []):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid transition from {current_status} to {new_status}",
        )

    # RETURNED (return-for-correction) requires a mandatory reason
    if new_status == "RETURNED" and not (status_update.return_reason or "").strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A reason is required to return an application for correction",
        )

    # REJECTED requires a mandatory reason
    if new_status == "REJECTED" and not (status_update.remarks or "").strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A reason is required to reject an application",
        )

    # Reopening a rejected application (admin-only) also requires a reason.
    if current_status == "REJECTED" and not (status_update.remarks or "").strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A reason is required to reopen a rejected application",
        )

    allowed_current_statuses = ROLE_ALLOWED_ACTIONS.get(current_user.role, [])
    if current_status not in allowed_current_statuses:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{current_user.role} cannot act on applications in {current_status} status",
        )

    old_values = {"status": current_status}
    application.status = new_status
    if new_status == "RETURNED":
        application.return_reason = status_update.return_reason
    if status_update.remarks:
        application.remarks = status_update.remarks

    db.commit()
    db.refresh(application)

    log_audit(
        db,
        current_user,
        "STATUS_CHANGE",
        "Application",
        entity_id=application.id,
        old_values=old_values,
        new_values={
            "status": new_status,
            "remarks": status_update.remarks,
            "return_reason": application.return_reason if new_status == "RETURNED" else None,
        },
    )
    return application


@router.post("/{application_id}/resubmit", response_model=ApplicationOut)
def resubmit_application(
    application_id: int,
    current_user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
):
    """Farmer resubmits a RETURNED application after making corrections.

    The application returns to SUBMITTED so the field officer can re-verify.
    All previous actions remain in the audit history.
    """
    application = (
        db.query(Application).filter(Application.id == application_id).first()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )

    if application.farmer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to resubmit this application",
        )

    if application.status != "RETURNED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only returned applications can be resubmitted",
        )

    old_values = {"status": application.status}
    application.status = "SUBMITTED"
    # Keep return_reason for history context but clear it from the active view
    previous_return_reason = application.return_reason
    application.return_reason = None

    db.commit()
    db.refresh(application)

    log_audit(
        db,
        current_user,
        "RESUBMIT",
        "Application",
        entity_id=application.id,
        old_values=old_values,
        new_values={
            "status": "SUBMITTED",
            "previous_return_reason": previous_return_reason,
        },
    )
    return application


@router.get("/{application_id}/ai-advice")
def get_ai_advice(
    application_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Genuine free cloud LLM advisory assistance for the current stage.

    Advisory only. The human officer always makes the final decision. If AI is
    unavailable, a clear message is returned and the workflow is not blocked.
    """
    from app.services import workflow_ai

    application = (
        db.query(Application).filter(Application.id == application_id).first()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )
    check_ownership_or_admin(application, current_user)

    status = application.status
    if status == "SUBMITTED":
        advice = workflow_ai.field_officer_verification_advice(db, application)
    elif status == "VERIFIED":
        advice = workflow_ai.agriculture_officer_approval_advice(db, application)
    elif status == "APPROVED":
        advice = workflow_ai.admin_distribution_advice(db, application)
    elif status == "RETURNED":
        advice = workflow_ai.farmer_submission_advice(db, application)
    else:
        advice = workflow_ai.farmer_submission_advice(db, application)

    return {
        "application_id": application_id,
        "stage": status,
        "ai_available": advice.available,
        "provider": advice.provider,
        "model": advice.model,
        "source": advice.source,
        "advisory_text": advice.text,
        "note": "AI output is advisory only; the human officer makes the final decision.",
    }


@router.get("/{application_id}/history", response_model=List[AuditLogOut])
def get_application_history(
    application_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Return the persistent audit history for a single application.

    Access is restricted to the owning farmer, officers, and admins.
    Audit records cannot be modified or deleted through application operations.
    """
    application = (
        db.query(Application).filter(Application.id == application_id).first()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )
    check_ownership_or_admin(application, current_user)
    return (
        db.query(AuditLog)
        .filter(
            AuditLog.entity_type == "Application",
            AuditLog.entity_id == application_id,
        )
        .order_by(AuditLog.created_at.asc(), AuditLog.id.asc())
        .all()
    )


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(
    application_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    application = (
        db.query(Application).filter(Application.id == application_id).first()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
        )

    db.delete(application)
    db.commit()

    log_audit(
        db,
        current_user,
        "DELETE",
        "Application",
        entity_id=application_id,
    )
