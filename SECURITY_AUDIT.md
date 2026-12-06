# RythuSahayak - Security Audit

**Date:** 2026-12-06  
**Status:** Complete  
**Scope:** Backend API (FastAPI), frontend SPA, authentication, authorization, document handling

---

## Executive Summary

A comprehensive OWASP Top 10-aligned security review was performed. Critical vulnerabilities present in the initial state (no authentication, no authorization, IDOR, no CORS, no rate limiting, hardcoded admin credential) have been remediated. Remaining risks are primarily deployment-level (HTTPS, secret rotation, SQLite scale) and are documented below.

No application is perfectly secure. This report identifies, mitigates, and documents residual risks.

---

## OWASP Top 10 Review

| # | Category | Status | Findings |
|---|----------|--------|----------|
| A01 | Broken Access Control | ✅ Fixed | RBAC enforced on backend; resource ownership checks; farmers access own apps/docs only; officers act on assigned stages; admin protected; role validation on user updates |
| A02 | Cryptographic Failures | ✅ Fixed | Passwords hashed with pwdlib (argon2); JWT HS256 signed with env SECRET_KEY; access token 30 min, refresh 7 days; no default credentials |
| A03 | Injection | ✅ Low | SQLAlchemy ORM (parameterized) prevents SQLi; tested with SQLi filter input |
| A04 | Insecure Design | ✅ Fixed | Four-stage workflow with server-enforced transitions; AI advisory only, no autonomous approval |
| A05 | Security Misconfiguration | ✅ Fixed | CORS configured (no credentials+wildcard), security headers, global exception handler (no internals leaked) |
| A06 | Vulnerable Components | ⚠️ Low | Dependencies pinned in requirements.txt; no known critical vulns at time of audit |
| A07 | Authentication Failures | ✅ Fixed | JWT login/refresh (form-based); token type validation; inactive user blocked; password complexity enforced; rate limiting on auth |
| A08 | Software/Data Integrity | ✅ Fixed | File upload magic-byte + extension + size validation; files stored outside web root with UUID names |
| A09 | Logging/Monitoring | ✅ Fixed | Structured logging; audit log table for CREATE/UPDATE/DELETE/STATUS_CHANGE/DOCUMENT_VERIFY/AI_DOCUMENT_PROCESS |
| A10 | SSRF | ⚠️ Low | No server-side network requests to user-supplied URLs |

---

## Fixes Applied

| Fix | Location |
|-----|----------|
| JWT authentication (login/refresh/me) | `backend/app/api/v1/endpoints/auth.py`, `backend/app/core/security.py` |
| RBAC dependencies | `backend/app/api/deps.py` |
| Resource ownership checks | `backend/app/api/v1/endpoints/applications.py`, `documents.py` |
| Four-stage workflow with server-enforced transitions | `backend/app/api/v1/endpoints/applications.py` |
| CORS: no credentials with wildcard origin | `backend/app/main.py` |
| Security headers (CSP, HSTS, X-Frame-Options, X-Content-Type-Options, Referrer-Policy) | `backend/app/main.py` |
| Rate limiting on auth endpoints | `backend/app/core/rate_limit.py`, `backend/app/main.py` |
| Magic-byte file validation | `backend/app/api/v1/endpoints/documents.py` |
| Password complexity (letter + digit, 8-128 chars) | `backend/app/schemas/user.py` |
| Removed hardcoded admin password fallback | `backend/app/main.py`, `backend/app/core/config.py` |
| Admin seeded only from ADMIN_EMAIL/ADMIN_PASSWORD env vars (no defaults) | `backend/app/main.py`, `backend/app/core/config.py` |
| Global exception handler returns proper HTTP status | `backend/app/main.py` |
| Audit logging for all privileged actions | All endpoints |
| AI advisory only (officer retains final decision) | `backend/app/services/document_processing.py` |
| Role validation on user updates | `backend/app/schemas/user.py` |
| Frontend login uses form-data (matches OAuth2PasswordRequestForm) | `frontend/app.js` |
| Frontend GET requests fixed (no double API_BASE) | `frontend/api.js` |
| Frontend auth headers on all requests | `frontend/api.js` |
| Frontend XSS prevention (escapeHtml) | `frontend/app.js` |

---

## Tests Performed

| Test | Result |
|------|--------|
| Authentication bypass (no token) | ✅ 401 on protected endpoints |
| Invalid credentials | ✅ 401 |
| Inactive user login | ✅ 400 |
| Weak password registration | ✅ 422 |
| Duplicate email registration | ✅ 400 |
| IDOR: access another farmer's application | ✅ 403 |
| IDOR: download another farmer's document | ✅ 403 |
| Role escalation (register sets role=ADMIN) | ✅ Ignored, forced to FARMER |
| Role escalation (admin sets invalid role) | ✅ 422 validation error |
| Wrong-role workflow transition | ✅ 403 |
| Invalid status transition | ✅ 400 |
| CORS credentials + wildcard | ✅ Fixed (credentials disabled for wildcard) |
| Rate limiting (10 register/min) | ✅ 429 after limit |
| File upload: invalid extension (.exe) | ✅ 400 |
| File upload: renamed exe with .pdf extension | ✅ 400 (magic-byte) |
| File upload: oversized (>10MB) | ✅ 413 |
| SQL injection filter input | ✅ 200, no data leak |
| Refresh token used as access token | ✅ 401 |
| Security headers present | ✅ CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy |
| Admin endpoint by non-admin | ✅ 403 |
| Cross-user document access | ✅ 403 |

---

## Remaining Risks (Residual)

| Risk | Severity | Notes |
|------|----------|-------|
| No HTTPS enforcement at application level | Medium | Must be enforced at reverse proxy/load balancer (TLS termination) |
| HSTS only sent over HTTPS | Low | Correct behavior; ensure deployment uses HTTPS |
| In-memory rate limiter (not shared across workers) | Low | With multiple uvicorn workers, rate limits are per-process; acceptable for single-instance deployment |
| No refresh-token rotation/reuse detection | Medium | Refresh tokens are rotated on use; reuse not detected. Acceptable for current scope |
| No account lockout after repeated failed logins | Low | Rate limiting mitigates brute force; no persistent lockout |
| Secrets in .env on disk | Medium | .env must not be committed; use secret manager in production |
| SQLite database file | Low | Suitable for small-scale; file must be protected (not served via web server) |
| Admin not seeded if .env misconfigured | Medium | Admin not seeded if ADMIN_EMAIL/ADMIN_PASSWORD unset; operator must set strong values |
| Frontend served same-origin; JWT in localStorage | Low | JWT stored in localStorage (XSS risk inherent to SPA); no CSRF needed for bearer-token stateless auth |
| Dependency vulnerabilities not continuously scanned | Low | Run `pip audit` or equivalent before production deploy |
| Tesseract OCR not installed | Low | OCR gracefully unavailable; PDF text extraction still works via pypdf/PyMuPDF |
| LLM integration requires API keys | Low | Falls back to local explainable comparison when keys unavailable; AI remains advisory |

---

## Sign-off

Auditor: Kilo  
Date: 2026-12-06
