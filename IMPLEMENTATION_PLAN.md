# RythuSahayak - Implementation Plan

**Date:** 2026-12-06  
**Base on:** PROJECT_ASSESSMENT.md  
**Goal:** Production-ready application with all 4 roles, 4-stage workflow, i18n, security, tests

---

## Phase Overview

| Phase | Focus | Status |
|-------|-------|--------|
| 1 | Inspection & Assessment | Complete |
| 2 | Configuration & Infrastructure | Complete |
| 3 | Authentication | Complete |
| 4 | Authorization | Complete |
| 5 | Database Schema + Migrations | Complete (Alembic initial migration) |
| 6 | Application Workflow | Complete |
| 7 | Document Management | Complete (genuine text extraction + optional LLM) |
| 8 | Admin Operations | Complete |
| 9 | Frontend | Complete (bugs fixed) |
| 10 | Security Hardening | Complete |
| 11 | Automated Testing | Complete (44 passed) |
| 12 | Deployment & Documentation | In progress |

---

## Phase Details

### Phase 1: Inspection & Assessment
All source files inspected. Baseline documented in PROJECT_ASSESSMENT.md.

### Phase 2: Configuration & Infrastructure
- `backend/.env.example` with all required env vars
- `backend/app/core/config.py` using pydantic-settings (ConfigDict)
- CORS configured (no credentials+wildcard)
- Structured logging
- `backend/requirements.txt` from venv

### Phase 3: Authentication
- JWT login/refresh with token type validation
- Password hashing with pwdlib (argon2)
- Password complexity (letter + digit, 8-128 chars)
- Login endpoint uses OAuth2PasswordRequestForm (form-data)
- Frontend login sends form-urlencoded data

### Phase 4: Authorization (RBAC)
- Role-based dependencies: require_farmer, require_field_officer, require_agriculture_officer, require_admin, require_officer
- Resource ownership checks
- Role validation on UserUpdate (4 approved roles only)

### Phase 5: Database Schema + Migrations
- All models with FK relationships, indexes, timestamps
- Alembic initialized with `alembic.ini`, `env.py`, initial migration
- `ensure_schema()` for backward compatibility with existing DBs

### Phase 6: Application Workflow (4 Stages)
- SUBMITTED → VERIFIED (Field Officer) → APPROVED (Agriculture Officer) → COMPLETED (Admin)
- REJECTED terminal from any stage by responsible officer
- Server-enforced transition validation

### Phase 7: Document Management
- Secure upload with extension + magic-byte + size validation
- UUID filenames, outside web root
- Authenticated download only
- Genuine document processing: PDF text extraction (pypdf/PyMuPDF), image OCR (Tesseract), optional free LLM advisory, local explainable comparison
- AI advisory only; officer makes final decision

### Phase 8: Admin Operations
- List users, get user, update role (validated), deactivate
- List all applications, audit logs

### Phase 9: Frontend
- SPA with hash-based routing
- Role-specific dashboards (Farmer, Field Officer, Agriculture Officer, Admin)
- i18n English/Telugu
- Form validation, loading states, error states
- Bugs fixed: login form-data, GET double-prefix, logout, nav-guest, auth headers, syntax error

### Phase 10: Security Hardening
- Rate limiting on auth endpoints
- Security headers (CSP, HSTS, X-Frame, etc.)
- No default admin credentials
- File magic-byte validation
- Input validation on all endpoints
- XSS prevention via escapeHtml()

### Phase 11: Automated Testing
- 6 test files, 44 tests, all passing
- Auth, authorization, workflow, documents, admin, security coverage

### Phase 12: Deployment & Documentation
- Deployment guide with Alembic migration instructions
- All documentation updated
