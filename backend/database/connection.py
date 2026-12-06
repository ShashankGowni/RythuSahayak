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

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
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
        conn.commit()