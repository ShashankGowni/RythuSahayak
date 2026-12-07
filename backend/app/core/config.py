from pydantic_settings import BaseSettings
from typing import List, Optional
from pydantic import ConfigDict
from pathlib import Path


class Settings(BaseSettings):
    # Application
    APP_NAME: str = "RythuSahayak"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    # Security
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Authentication hardening
    FRONTEND_BASE_URL: str = "http://localhost:8000"
    # Set automatically by Render; used as the public base URL when
    # FRONTEND_BASE_URL is not explicitly configured.
    RENDER_EXTERNAL_URL: Optional[str] = None
    # Domains accepted for officer access requests (comma-separated).
    GOV_EMAIL_DOMAINS: str = "gov.in,ap.gov.in,telangana.gov.in,nic.in"
    REQUIRE_EMAIL_VERIFICATION: bool = False
    EMAIL_TOKEN_EXPIRE_MINUTES: int = 60
    RESET_TOKEN_EXPIRE_MINUTES: int = 30
    MAX_LOGIN_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15
    # Demo only: returns verification/reset tokens in API responses so
    # evaluators can test without an email provider.
    DEMO_MODE: bool = False

    # Email delivery (optional). Without SMTP, emails are logged locally.
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: str = "no-reply@rythusahayak.gov.in"
    SMTP_USE_TLS: bool = True

    # Database
    DATABASE_URL: str = "sqlite:///./rythusahayak.db"

    # CORS (comma-separated string in .env)
    CORS_ORIGINS: str = "*"

    # File Upload
    UPLOAD_DIR: str = "./uploads"
    MAX_FILE_SIZE_MB: int = 10

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "./logs/app.log"

    # Admin seeding (must be set in .env; no default credentials)
    ADMIN_EMAIL: Optional[str] = None
    ADMIN_PASSWORD: Optional[str] = None

    # Optional demo data for evaluators (OFF by default; never enable in production)
    SEED_DEMO_DATA: bool = False
    DEMO_PASSWORD: str = "Demo@12345"

    # Rate limiting
    TRUSTED_PROXY: bool = False

    # --- Free cloud LLM providers (FREE TIER ONLY; no paid fallback) ---
    # Primary provider: gemini | groq | openrouter | none
    LLM_PRIMARY_PROVIDER: str = "gemini"
    # Optional secondary free provider (only used if it has a verified free tier)
    LLM_SECONDARY_PROVIDER: str = "none"

    # Google Gemini (free tier; https://aistudio.google.com/apikey)
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-flash-latest"

    # Groq (free tier; https://console.groq.com/keys)
    GROQ_API_KEY: Optional[str] = None
    GROQ_MODEL: str = "openai/gpt-oss-120b"

    # OpenRouter (free tier; MUST use a ":free" model only)
    OPENROUTER_API_KEY: Optional[str] = None
    OPENROUTER_MODEL: str = "google/gemma-4-31b-it:free"

    # LLM request behaviour
    LLM_TIMEOUT_SECONDS: int = 30
    LLM_MAX_INPUT_CHARS: int = 6000
    # When true, a real cloud call is attempted. When false (e.g. tests without
    # keys), the service reports AI as unavailable and never blocks the workflow.
    LLM_ENABLED: bool = True

    model_config = ConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )

    @property
    def frontend_base_url(self) -> str:
        """Public URL used in email links (reset / verification).

        Prefers an explicit FRONTEND_BASE_URL, then Render's auto-injected
        RENDER_EXTERNAL_URL, so deployed emails never point at localhost.
        """
        base = self.FRONTEND_BASE_URL
        if base == "http://localhost:8000" and self.RENDER_EXTERNAL_URL:
            base = self.RENDER_EXTERNAL_URL
        return base.rstrip("/")

    @property
    def gov_email_domains_list(self) -> List[str]:
        return [d.strip().lower() for d in self.GOV_EMAIL_DOMAINS.split(",") if d.strip()]

    @property
    def cors_origins_list(self) -> List[str]:
        if self.CORS_ORIGINS == "*":
            return ["*"]
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def base_dir(self) -> Path:
        """Backend directory (where this config file's parent's parent is)."""
        return Path(__file__).resolve().parents[1]

    @property
    def upload_dir(self) -> Path:
        """Absolute upload directory path."""
        path = Path(self.UPLOAD_DIR)
        if not path.is_absolute():
            path = self.base_dir / path
        return path

    @property
    def database_path(self) -> Path:
        """Absolute database path for SQLite."""
        if self.DATABASE_URL.startswith("sqlite:///"):
            db_path = self.DATABASE_URL[len("sqlite:///"):]
            path = Path(db_path)
            if not path.is_absolute():
                path = self.base_dir / path
            return path
        return None


settings = Settings()
