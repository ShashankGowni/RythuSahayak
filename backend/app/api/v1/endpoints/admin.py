from typing import List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.api.deps import (
    get_db,
    get_current_active_user,
    require_admin,
)
from app.schemas.application import ApplicationOut
from app.schemas.audit import AuditLogOut
from models.audit import AuditLog
from models.application import Application
from models.user import User

router = APIRouter()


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
