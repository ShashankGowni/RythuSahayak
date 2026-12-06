from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base
from pathlib import Path

from app.core.config import settings

# Resolve base directory (backend folder)
BASE_DIR = Path(__file__).resolve().parents[1]

# Resolve DATABASE_URL - handle relative SQLite paths
DATABASE_URL = settings.DATABASE_URL
if DATABASE_URL.startswith("sqlite:///") and not DATABASE_URL.startswith("sqlite:////"):
    # Relative path - make it relative to BASE_DIR
    relative_path = DATABASE_URL[len("sqlite:///"):]
    absolute_path = BASE_DIR / relative_path
    DATABASE_URL = f"sqlite:///{absolute_path}"

IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine = create_engine(
    DATABASE_URL,
    # check_same_thread is a SQLite-only option; passing it to Postgres fails.
    connect_args={"check_same_thread": False} if IS_SQLITE else {},
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()


def ensure_schema() -> None:
    """Add columns that may be missing from existing (pre-migration) SQLite tables.
    Safe to run repeatedly; no-op when columns already exist."""
    if not IS_SQLITE:
        # PostgreSQL and other databases use Alembic migrations instead of
        # the SQLite PRAGMA-based compatibility shim below.
        return

    from models.document import Document  # noqa: F401  (ensures model registered)

    inspector_cols = {}
    with engine.connect() as conn:
        for table in ("documents", "applications", "users", "audit_logs"):
            try:
                rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
                inspector_cols[table] = {r[1] for r in rows}
            except Exception:
                inspector_cols[table] = set()

    with engine.connect() as conn:
        # documents: AI processing fields
        doc_cols = inspector_cols.get("documents", set())
        if "ai_status" not in doc_cols:
            conn.execute(text("ALTER TABLE documents ADD COLUMN ai_status VARCHAR"))
        if "ai_confidence" not in doc_cols:
            conn.execute(text("ALTER TABLE documents ADD COLUMN ai_confidence REAL"))
        if "ai_remarks" not in doc_cols:
            conn.execute(text("ALTER TABLE documents ADD COLUMN ai_remarks TEXT"))
        if "ai_processed_at" not in doc_cols:
            conn.execute(text("ALTER TABLE documents ADD COLUMN ai_processed_at DATETIME"))
        # applications: return-for-correction reason
        app_cols = inspector_cols.get("applications", set())
        if "return_reason" not in app_cols:
            conn.execute(text("ALTER TABLE applications ADD COLUMN return_reason TEXT"))

        # users: authentication/identity fields
        user_cols = inspector_cols.get("users", set())
        if "email_verified" not in user_cols:
            conn.execute(
                text("ALTER TABLE users ADD COLUMN email_verified BOOLEAN DEFAULT 0")
            )
            # Grandfather existing accounts as verified; only new accounts start unverified.
            conn.execute(text("UPDATE users SET email_verified = 1"))
        if "phone_number" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN phone_number VARCHAR"))
        if "phone_verified" not in user_cols:
            conn.execute(
                text("ALTER TABLE users ADD COLUMN phone_verified BOOLEAN DEFAULT 0")
            )
        if "verification_token_hash" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN verification_token_hash VARCHAR"))
        if "verification_expires_at" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN verification_expires_at DATETIME"))
        if "reset_token_hash" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN reset_token_hash VARCHAR"))
        if "reset_expires_at" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN reset_expires_at DATETIME"))
        if "phone_otp_hash" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN phone_otp_hash VARCHAR"))
        if "phone_otp_expires_at" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN phone_otp_expires_at DATETIME"))
        if "failed_login_attempts" not in user_cols:
            conn.execute(
                text("ALTER TABLE users ADD COLUMN failed_login_attempts INTEGER DEFAULT 0")
            )
        if "locked_until" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN locked_until DATETIME"))
        if "token_version" not in user_cols:
            conn.execute(
                text("ALTER TABLE users ADD COLUMN token_version INTEGER DEFAULT 0")
            )
        if "last_login_at" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN last_login_at DATETIME"))
        for column, ddl in (
            ("officer_request_status", "VARCHAR DEFAULT 'NONE'"),
            ("officer_requested_role", "VARCHAR"),
            ("employee_id", "VARCHAR"),
            ("department", "VARCHAR"),
            ("officer_request_note", "TEXT"),
            ("officer_requested_at", "DATETIME"),
            ("officer_reviewed_by", "INTEGER"),
            ("officer_reviewed_at", "DATETIME"),
        ):
            if column not in user_cols:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN {column} {ddl}"))
        conn.commit()