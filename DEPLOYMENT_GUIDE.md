# RythuSahayak - Deployment Guide

**Date:** 2026-12-06  
**Status:** Complete

---

## Prerequisites

- Python 3.12+
- pip/venv
- Node.js (not required for frontend; static HTML/JS served by backend)

---

## Installation

1. Clone the repository
2. Create virtual environment:
   ```
   cd backend
   python -m venv venv
   venv\Scripts\activate        # Windows
   source venv/bin/activate     # Linux/macOS
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and fill in production values:
   ```
   cp .env.example .env
   ```
   **Required:** set a strong `SECRET_KEY`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD`.
   Optional: set `GEMINI_API_KEY`, `GROQ_API_KEY`, or `OPENROUTER_API_KEY` for free cloud LLM advisory (AI remains advisory without keys).
4. Run database migrations:
   ```
   venv\Scripts\python -m alembic upgrade head   # Windows
   python -m alembic upgrade head                # Linux/macOS
   ```
5. Run the application:
   ```
   python run.py
   # or
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```

The backend serves both the API (under `/api/v1`) and the frontend SPA (at `/`). Frontend static assets are served from `/static`.

---

## Environment Variables

| Variable | Description | Required | Default |
|----------|-------------|----------|---------|
| `APP_NAME` | Application name | No | RythuSahayak |
| `APP_VERSION` | Application version | No | 1.0.0 |
| `DEBUG` | Debug mode | No | false |
| `SECRET_KEY` | JWT signing secret (strong, random) | **Yes** | – |
| `ALGORITHM` | JWT algorithm | No | HS256 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token TTL | No | 30 |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh token TTL | No | 7 |
| `DATABASE_URL` | Database connection string | No | sqlite:///./rythusahayak.db |
| `CORS_ORIGINS` | Allowed CORS origins (comma-separated) | No | * |
| `UPLOAD_DIR` | Document upload directory | No | ./uploads |
| `MAX_FILE_SIZE_MB` | Max upload file size in MB | No | 10 |
| `LOG_LEVEL` | Logging level | No | INFO |
| `LOG_FILE` | Log file path | No | ./logs/app.log |
| `ADMIN_EMAIL` | Seeded admin email | **Yes** | – |
| `ADMIN_PASSWORD` | Seeded admin password (strong) | **Yes** | – |
| `LLM_PRIMARY_PROVIDER` | Free LLM provider: gemini/groq/openrouter/none | No | gemini |
| `LLM_SECONDARY_PROVIDER` | Secondary free provider | No | none |
| `GEMINI_API_KEY` | Google Gemini API key (free tier) | No | – |
| `GEMINI_MODEL` | Gemini model | No | gemini-flash-latest |
| `GROQ_API_KEY` | Groq API key (free tier) | No | – |
| `GROQ_MODEL` | Groq model | No | llama-3.3-70b-versatile |
| `OPENROUTER_API_KEY` | OpenRouter API key (free tier, :free models only) | No | – |
| `OPENROUTER_MODEL` | OpenRouter model (must be a `:free` model) | No | google/gemma-4-31b-it:free |
| `LLM_ENABLED` | Enable cloud LLM calls | No | true |
| `LLM_TIMEOUT_SECONDS` | LLM request timeout | No | 30 |

> Never commit `.env`. Never hardcode `SECRET_KEY` or `ADMIN_PASSWORD`. The admin user is seeded only when both `ADMIN_EMAIL` and `ADMIN_PASSWORD` are set. Without them, no admin user is created and no default credentials exist.

---

## Running Tests

```
cd backend
pip install pytest httpx pytest-asyncio  # already in requirements.txt
pytest
```

Expected: 44 passed, 0 failed.

Tests use a separate test database (`test_rythusahayak.db`) that is created and destroyed automatically.

---

## Database Migrations (Alembic)

Alembic is configured for schema migrations.

- Create a new migration:
  ```
  python -m alembic revision --autogenerate -m "description"
  ```
- Apply migrations:
  ```
  python -m alembic upgrade head
  ```
- Stamp existing database as current (for databases created before Alembic):
  ```
  python -m alembic stamp head
  ```

The initial migration (`b5acb991845b_initial_schema.py`) creates all tables: users, applications, documents, audit_logs.

---

## Production Considerations

- Use a production ASGI server (uvicorn with multiple workers, or Gunicorn + uvicorn workers)
- **Enable HTTPS** (TLS termination at reverse proxy/load balancer); HSTS header is sent only over HTTPS
- Set restrictive `CORS_ORIGINS` to your frontend domain(s) (not `*` in production)
- Use PostgreSQL/MySQL instead of SQLite for production scale and concurrency
- Rotate `SECRET_KEY` regularly; store secrets in a secret manager, not `.env`
- Set up log rotation
- Backup the SQLite database regularly (or migrate to PostgreSQL)
- Protect the `uploads/` directory: it must NOT be served directly by the web server (documents are served only via the authenticated `/api/v1/documents/{id}/download` endpoint)
- Run `pip audit` or equivalent dependency vulnerability scan before deploy
- The in-memory rate limiter is per-process; with multiple workers, limits apply per-process
- Tesseract OCR binary is not required; PDF text extraction works via pypdf/PyMuPDF. Install Tesseract for image OCR support.
- LLM integration is optional; without API keys, the system uses local explainable comparison. AI is always advisory.

---

## Architecture

- **Backend:** FastAPI, SQLAlchemy 2.x, SQLite (dev), JWT (python-jose), pwdlib (argon2)
- **Frontend:** Vanilla HTML/JS SPA, Tailwind CSS (CDN), hash-based routing
- **i18n:** English and Telugu (client-side)
- **API:** `/api/v1` with versioned routes
- **Auth:** Bearer JWT; access token 30 min, refresh token 7 days
- **Workflow:** SUBMITTED → VERIFIED (Field Officer) → APPROVED (Agriculture Officer) → COMPLETED (Admin); REJECTED terminal from any stage
- **AI:** Local document text extraction + optional free cloud LLM advisory; human officer makes final decisions
- **Migrations:** Alembic

---

## Known Limitations & Residual Risks

- SQLite used (suitable for small-scale deployment)
- In-memory rate limiter (per-process with multiple workers)
- No refresh-token rotation/reuse detection
- JWT stored in browser localStorage (inherent SPA XSS consideration)
- No HTTPS enforcement at application level (enforce at reverse proxy)
- Document vulnerability scanning limited to magic-byte + extension + size checks
- Tesseract OCR binary not installed; OCR gracefully unavailable
- LLM integration requires API keys; falls back to local comparison when unavailable
- Admin not seeded if ADMIN_EMAIL/ADMIN_PASSWORD unset

See `SECURITY_AUDIT.md` for the full risk register.
