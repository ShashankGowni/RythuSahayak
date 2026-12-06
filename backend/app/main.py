import logging
import logging.config
from pathlib import Path
from fastapi import FastAPI, Request, status
from fastapi.exceptions import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from app.core.config import settings
from app.core.rate_limit import rate_limit_middleware
from app.core.security import hash_password
from database.connection import engine, Base, ensure_schema
from database.session import SessionLocal
import models


def _resolve_frontend_dir() -> Path:
    """Locate the frontend directory whether the app is started from the
    backend/ folder or the project root."""
    candidates = [
        Path("frontend"),
        Path(__file__).resolve().parents[2] / "frontend",
        Path(__file__).resolve().parents[1] / "frontend",
    ]
    for c in candidates:
        if (c / "index.html").exists():
            return c
    return candidates[0]


FRONTEND_DIR = _resolve_frontend_dir()

# Configure structured logging
logging.config.dictConfig(
    {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "default": {
                "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "default",
                "stream": "ext://sys.stdout",
            },
        },
        "root": {
            "level": settings.LOG_LEVEL,
            "handlers": ["console"],
        },
    }
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="RythuSahayak API",
    description="Farmer Subsidized Seed Distribution Workflow",
    version=settings.APP_VERSION,
)

# CORS middleware (credentials not allowed with wildcard origins)
cors_origins = settings.cors_origins_list
allow_credentials = cors_origins != ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.middleware("http")(rate_limit_middleware)


# Security headers middleware
@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' https://cdn.tailwindcss.com; "
        "style-src 'self' https://cdn.tailwindcss.com 'unsafe-inline'; "
        "img-src 'self' data:; "
        "connect-src 'self';"
    )
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


# Always revalidate the SPA shell and its JS, so a stale cached module can never
# leave the page half-broken after a deploy or edit.
@app.middleware("http")
async def frontend_no_cache(request: Request, call_next):
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


# Global exception handler (does not intercept HTTPException / validation errors)
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    if isinstance(exc, HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )
    logger.error("Unhandled error", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )


# Include API routes
from app.api.v1.api import api_router

app.include_router(api_router, prefix="/api/v1")


# Serve frontend static assets
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="frontend")


# Frontend routes (SPA)
@app.get("/")
def frontend_root():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


# Health check
@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


# Create tables on a fresh database (idempotent), then add any new columns.
Base.metadata.create_all(bind=engine)
ensure_schema()


# Seed admin user if not exists (credentials from env, no hardcoded fallback)
def seed_admin():
    admin_email = settings.ADMIN_EMAIL
    admin_password = settings.ADMIN_PASSWORD
    if not admin_email or not admin_password:
        logger.warning("ADMIN_EMAIL/ADMIN_PASSWORD not set; admin user not seeded")
        return
    db = SessionLocal()
    try:
        admin = db.query(models.User).filter(models.User.role == "ADMIN").first()
        if not admin:
            admin_user = models.User(
                full_name="System Administrator",
                email=admin_email,
                hashed_password=hash_password(admin_password),
                role="ADMIN",
                is_active=True,
                email_verified=True,
            )
            db.add(admin_user)
            db.commit()
            logger.info("Admin user seeded from environment")
    finally:
        db.close()


seed_admin()


# Optional demo data for evaluators (only when SEED_DEMO_DATA=true)
if settings.SEED_DEMO_DATA:
    from demo_data import seed_demo_data

    seed_demo_data()
