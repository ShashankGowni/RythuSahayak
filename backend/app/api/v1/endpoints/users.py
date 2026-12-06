import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.core.security import hash_password
from app.schemas.user import UserOut, UserUpdate
from models.audit import AuditLog
from models.user import User

router = APIRouter()


def _audit_user_change(
    db: Session,
    actor: User,
    target: User,
    old_values: dict,
    new_values: dict,
) -> None:
    if not new_values:
        return
    db.add(
        AuditLog(
            user_id=actor.id,
            action="USER_UPDATE",
            entity_type="User",
            entity_id=target.id,
            old_values=json.dumps(old_values),
            new_values=json.dumps(new_values),
        )
    )
    db.commit()


@router.get("", response_model=List[UserOut])
def list_users(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return db.query(User).order_by(User.id.asc()).all()


@router.get("/{user_id}", response_model=UserOut)
def get_user(
    user_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    user_data: UserUpdate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )

    update_data = user_data.model_dump(exclude_unset=True)

    # Prevent an admin from locking themselves out.
    if user.id == current_user.id:
        if update_data.get("role") not in (None, "ADMIN"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot remove your own admin role",
            )
        if update_data.get("is_active") is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot deactivate your own account",
            )

    if "email" in update_data and update_data["email"] != user.email:
        existing = (
            db.query(User).filter(User.email == update_data["email"]).first()
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered",
            )

    old_values = {
        "role": user.role,
        "is_active": user.is_active,
        "email": user.email,
    }

    new_password = update_data.pop("password", None)
    for field, value in update_data.items():
        setattr(user, field, value)
    if new_password:
        user.hashed_password = hash_password(new_password)

    db.commit()
    db.refresh(user)

    changed = {
        key: value
        for key, value in update_data.items()
        if old_values.get(key) != value
    }
    if new_password:
        changed["password"] = "changed"
    _audit_user_change(db, current_user, user, old_values, changed)
    return user


@router.patch("/{user_id}/deactivate", response_model=UserOut)
def deactivate_user(
    user_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own account",
        )
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )
    old_values = {"is_active": user.is_active}
    user.is_active = False
    db.commit()
    db.refresh(user)
    _audit_user_change(db, current_user, user, old_values, {"is_active": False})
    return user
