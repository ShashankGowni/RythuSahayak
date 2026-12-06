import json
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.api.deps import (
    get_db,
    require_admin,
)
from app.schemas.application import ApplicationOut
from app.schemas.audit import AuditLogOut
from app.schemas.auth import OfficerAccessDecision, OfficerRequestOut
from models.audit import AuditLog
from models.application import Application
from models.user import User

router = APIRouter()


def _audit(db: Session, actor: User, action: str, target: User, values: dict) -> None:
    db.add(
        AuditLog(
            user_id=actor.id,
            action=action,
            entity_type="User",
            entity_id=target.id,
            new_values=json.dumps(values),
        )
    )
    db.commit()


@router.get("/role-requests", response_model=List[OfficerRequestOut])
def list_role_requests(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = (
        db.query(User)
        .filter(User.officer_request_status == "PENDING")
        .order_by(User.officer_requested_at.asc())
        .all()
    )
    return [
        OfficerRequestOut(
            user_id=u.id,
            full_name=u.full_name,
            email=u.email,
            requested_role=u.officer_requested_role,
            employee_id=u.employee_id,
            department=u.department,
            status=u.officer_request_status,
            note=u.officer_request_note,
            requested_at=u.officer_requested_at,
            email_verified=u.email_verified,
        )
        for u in users
    ]


@router.post("/role-requests/{user_id}/approve", response_model=OfficerRequestOut)
def approve_role_request(
    user_id: int,
    decision: OfficerAccessDecision,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user or user.officer_request_status != "PENDING":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No pending officer access request for this user",
        )
    requested = user.officer_requested_role
    if requested not in ("FIELD_OFFICER", "AGRICULTURE_OFFICER"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Requested role is invalid; ask the user to request again",
        )

    old_role = user.role
    user.role = requested
    user.officer_request_status = "APPROVED"
    user.officer_request_note = decision.reason
    user.officer_reviewed_by = current_user.id
    user.officer_reviewed_at = datetime.now(timezone.utc)
    # Force a fresh login so the new role is reflected in a new token.
    user.token_version = (user.token_version or 0) + 1
    db.commit()
    db.refresh(user)

    _audit(
        db,
        current_user,
        "OFFICER_ACCESS_APPROVED",
        user,
        {"old_role": old_role, "new_role": requested, "reason": decision.reason},
    )
    return OfficerRequestOut(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        requested_role=requested,
        employee_id=user.employee_id,
        department=user.department,
        status=user.officer_request_status,
        note=user.officer_request_note,
        requested_at=user.officer_requested_at,
        email_verified=user.email_verified,
    )


@router.post("/role-requests/{user_id}/reject", response_model=OfficerRequestOut)
def reject_role_request(
    user_id: int,
    decision: OfficerAccessDecision,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user or user.officer_request_status != "PENDING":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No pending officer access request for this user",
        )

    user.officer_request_status = "REJECTED"
    user.officer_request_note = decision.reason or "Request rejected by administrator"
    user.officer_reviewed_by = current_user.id
    user.officer_reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    _audit(
        db,
        current_user,
        "OFFICER_ACCESS_REJECTED",
        user,
        {"requested_role": user.officer_requested_role, "reason": user.officer_request_note},
    )
    return OfficerRequestOut(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        requested_role=user.officer_requested_role,
        employee_id=user.employee_id,
        department=user.department,
        status=user.officer_request_status,
        note=user.officer_request_note,
        requested_at=user.officer_requested_at,
        email_verified=user.email_verified,
    )


@router.get("/applications", response_model=List[ApplicationOut])
def list_all_applications(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    status: str = Query(None),
):
    query = db.query(Application)
    if status:
        query = query.filter(Application.status == status)
    return query.offset(skip).limit(limit).all()


@router.get("/audit-logs", response_model=List[AuditLogOut])
def get_audit_logs(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    return (
        db.query(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
