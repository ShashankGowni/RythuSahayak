"""Optional demo data for evaluators (never enabled by default).

Enable with ``SEED_DEMO_DATA=true``. Creates one account per role and a set of
applications spread across every workflow stage so the full flow can be tested
immediately after deployment. Passwords come from ``DEMO_PASSWORD``.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

from app.core.config import settings
from app.core.security import hash_password
from database.session import SessionLocal
from models.application import Application
from models.audit import AuditLog
from models.user import User

logger = logging.getLogger(__name__)

DEMO_USERS = [
    ("రవి కుమార్", "farmer@rythusahayak.gov.in", "FARMER"),
    ("లక్ష్మి దేవి", "field@rythusahayak.gov.in", "FIELD_OFFICER"),
    ("సురేష్ రావు", "agri@rythusahayak.gov.in", "AGRICULTURE_OFFICER"),
]

# (farmer, village, district, seed type, quantity, status, remarks, return reason, age days)
DEMO_APPLICATIONS = [
    ("రవి కుమార్", "Nandigama", "Krishna", "Paddy", 10, "SUBMITTED", None, None, 12),
    ("రవి కుమార్", "Nandigama", "Krishna", "Paddy", 8, "VERIFIED", "All documents verified", None, 9),
    ("రవి కుమార్", "Penamaluru", "Krishna", "Cotton", 6, "APPROVED", "Eligible; approved for 6 kg", None, 6),
    ("రవి కుమార్", "Nandigama", "Krishna", "Maize", 15, "RETURNED", None, "Land record is unreadable. Please upload a clear copy.", 4),
    ("రవి కుమార్", "Penamaluru", "Krishna", "Paddy", 5, "COMPLETED", "Seeds distributed at the mandal office", None, 2),
    ("రవి కుమార్", "Nandigama", "Krishna", "Paddy", 20, "REJECTED", "Applicant already received the subsidy this season", None, 1),
]


def seed_demo_data() -> dict:
    """Create demo users and applications. Idempotent; safe to call on startup."""
    db = SessionLocal()
    created_users = 0
    created_apps = 0
    try:
        users: dict[str, User] = {}
        for full_name, email, role in DEMO_USERS:
            user = db.query(User).filter(User.email == email).first()
            if user is None:
                user = User(
                    full_name=full_name,
                    email=email,
                    hashed_password=hash_password(settings.DEMO_PASSWORD),
                    role=role,
                    is_active=True,
                    email_verified=True,
                )
                db.add(user)
                db.commit()
                db.refresh(user)
                created_users += 1
            users[role] = user

        farmer = users["FARMER"]
        if db.query(Application).filter(Application.farmer_id == farmer.id).first():
            return {
                "created_users": created_users,
                "created_applications": 0,
                "note": "Demo applications already exist; skipped.",
            }

        field_officer = users["FIELD_OFFICER"]
        agri_officer = users["AGRICULTURE_OFFICER"]
        admin = db.query(User).filter(User.role == "ADMIN").first()
        now = datetime.now(timezone.utc)

        for index, (
            farmer_name,
            village,
            district,
            seed_type,
            quantity,
            status,
            remarks,
            return_reason,
            age_days,
        ) in enumerate(DEMO_APPLICATIONS, start=1):
            created_at = now - timedelta(days=age_days, hours=index)
            app = Application(
                farmer_id=farmer.id,
                farmer_name=farmer_name,
                village=village,
                district=district,
                seed_type=seed_type,
                quantity=quantity,
                status=status,
                remarks=remarks,
                return_reason=return_reason,
                created_at=created_at,
                updated_at=created_at,
            )
            db.add(app)
            db.commit()
            db.refresh(app)
            created_apps += 1

            events = [
                (farmer, "CREATE", None, {"status": "SUBMITTED"}),
            ]
            if status in ("VERIFIED", "APPROVED", "COMPLETED"):
                events.append((field_officer, "STATUS_CHANGE", "SUBMITTED", {"status": "VERIFIED"}))
            if status in ("APPROVED", "COMPLETED"):
                events.append((agri_officer, "STATUS_CHANGE", "VERIFIED", {"status": "APPROVED"}))
            if status == "COMPLETED" and admin:
                events.append((admin, "STATUS_CHANGE", "APPROVED", {"status": "COMPLETED"}))
            if status == "RETURNED":
                events.append((field_officer, "STATUS_CHANGE", "SUBMITTED", {"status": "RETURNED", "return_reason": return_reason}))
            if status == "REJECTED":
                events.append((field_officer, "STATUS_CHANGE", "SUBMITTED", {"status": "REJECTED", "remarks": remarks}))

            for actor, action, old_status, new_values in events:
                db.add(
                    AuditLog(
                        user_id=actor.id if actor else None,
                        action=action,
                        entity_type="Application",
                        entity_id=app.id,
                        old_values=(
                            json.dumps({"status": old_status}) if old_status else None
                        ),
                        new_values=json.dumps(new_values),
                        created_at=created_at,
                    )
                )
            db.commit()

        logger.info(
            "Demo data seeded: %s users, %s applications", created_users, created_apps
        )
        return {
            "created_users": created_users,
            "created_applications": created_apps,
            "note": "Demo data ready.",
        }
    finally:
        db.close()
