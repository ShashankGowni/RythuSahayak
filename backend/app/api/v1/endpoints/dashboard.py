"""Role-aware dashboard endpoint with real backend statistics.

Returns real counts computed from the database (never fabricated). Officers see
the applications they can act on; farmers see their own. Priority is based on
transparent, explainable criteria (what this role can act on + application age).
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_active_user
from models.application import Application
from models.user import User

router = APIRouter()

# Role-aware priority: what THIS worker can act on comes first.
ROLE_PRIORITY = {
    "FARMER": {"RETURNED": 0, "SUBMITTED": 1, "VERIFIED": 2, "APPROVED": 3},
    "FIELD_OFFICER": {"SUBMITTED": 0, "RETURNED": 1, "VERIFIED": 2, "APPROVED": 3},
    "AGRICULTURE_OFFICER": {"VERIFIED": 0, "SUBMITTED": 1, "RETURNED": 2, "APPROVED": 3},
    "ADMIN": {"APPROVED": 0, "VERIFIED": 1, "SUBMITTED": 2, "RETURNED": 3},
}

# Statuses this role can actually move forward (used for "requires attention").
ACTIONABLE = {
    "FARMER": {"RETURNED"},
    "FIELD_OFFICER": {"SUBMITTED"},
    "AGRICULTURE_OFFICER": {"VERIFIED"},
    "ADMIN": {"APPROVED"},
}

ACTIVE_STATUSES = ("RETURNED", "SUBMITTED", "VERIFIED", "APPROVED")

REASONS = {
    ("FARMER", "RETURNED"): "Correct the application and resubmit",
    ("FARMER", "SUBMITTED"): "Submitted; awaiting field verification",
    ("FARMER", "VERIFIED"): "Verified; awaiting agriculture approval",
    ("FARMER", "APPROVED"): "Approved; awaiting seed distribution",
    ("FIELD_OFFICER", "SUBMITTED"): "Awaiting your field verification",
    ("FIELD_OFFICER", "RETURNED"): "Waiting for the farmer to resubmit",
    ("FIELD_OFFICER", "VERIFIED"): "Verified; awaiting agriculture approval",
    ("FIELD_OFFICER", "APPROVED"): "Approved; awaiting distribution",
    ("AGRICULTURE_OFFICER", "VERIFIED"): "Awaiting your approval decision",
    ("AGRICULTURE_OFFICER", "SUBMITTED"): "Awaiting field verification",
    ("AGRICULTURE_OFFICER", "RETURNED"): "Waiting for the farmer to resubmit",
    ("AGRICULTURE_OFFICER", "APPROVED"): "Approved; awaiting distribution",
    ("ADMIN", "APPROVED"): "Awaiting your seed distribution",
    ("ADMIN", "VERIFIED"): "Awaiting agriculture approval",
    ("ADMIN", "SUBMITTED"): "Awaiting field verification",
    ("ADMIN", "RETURNED"): "Waiting for the farmer to resubmit",
}


def _scope_query(db: Session, user: User):
    query = db.query(Application)
    if user.role == "FARMER":
        query = query.filter(Application.farmer_id == user.id)
    return query


def _priority_reason(status: str, role: str) -> str:
    return REASONS.get(
        (role, status),
        {
            "RETURNED": "Waiting for the farmer to resubmit",
            "SUBMITTED": "Awaiting field verification",
            "VERIFIED": "Awaiting agriculture approval",
            "APPROVED": "Awaiting seed distribution",
        }.get(status, "Requires attention"),
    )


@router.get("/ai-status")
def get_ai_status():
    """Report whether a free cloud LLM provider is configured (no secrets)."""
    from app.services.llm import llm_service

    providers = [
        {"name": p.name, "model": p.model} for p in llm_service.configured_providers()
    ]
    return {
        "ai_enabled": llm_service.is_available(),
        "configured_providers": providers,
        "note": (
            "Free-tier cloud LLM only. No local LLM, no paid fallback. "
            "If unavailable, the workflow continues normally without AI."
        ),
    }


@router.get("/dashboard")
def get_dashboard(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    query = _scope_query(db, current_user)
    apps = query.all()

    counts = {
        "total": len(apps),
        "submitted": 0,
        "verified": 0,
        "approved": 0,
        "completed": 0,
        "returned": 0,
        "rejected": 0,
    }
    for a in apps:
        key = (a.status or "").lower()
        if key in counts:
            counts[key] += 1

    # Applications requiring attention = active (non-terminal) items.
    attention = [a for a in apps if a.status in ACTIVE_STATUSES]
    actionable = ACTIONABLE.get(current_user.role, set())
    pending_for_you = [a for a in attention if a.status in actionable]
    now = datetime.now(timezone.utc)

    def age_days(a: Application) -> float:
        if not a.created_at:
            return 0.0
        created = a.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return max(0.0, (now - created).total_seconds() / 86400.0)

    priority_order = ROLE_PRIORITY.get(current_user.role, {})
    attention.sort(
        key=lambda a: (priority_order.get(a.status, 9), -age_days(a), a.id)
    )

    priority_list = [
        {
            "id": a.id,
            "farmer_name": a.farmer_name,
            "status": a.status,
            "village": a.village,
            "district": a.district,
            "age_days": round(age_days(a), 1),
            "needs_my_action": a.status in actionable,
            "reason": _priority_reason(a.status, current_user.role),
        }
        for a in attention[:10]
    ]

    return {
        "role": current_user.role,
        "counts": counts,
        "pending_verification": counts["submitted"],
        "pending_approval": counts["verified"],
        "pending_distribution": counts["approved"],
        "returned": counts["returned"],
        "rejected": counts["rejected"],
        "completed": counts["completed"],
        "requires_attention": len(pending_for_you),
        "active_total": len(attention),
        "actionable_statuses": sorted(actionable),
        "priority_applications": priority_list,
        "priority_criteria": (
            "Sorted by what your role can act on first, then by application age "
            "(oldest first) within the same status."
        ),
    }
