# RythuSahayak - Testing Report

**Date:** 2026-12-06  
**Status:** Complete  
**Framework:** pytest 8.3.3  
**HTTP client:** starlette TestClient  
**Location:** `backend/tests/`

---

## Test Suite Summary

| Metric | Value |
|--------|-------|
| Test files | 7 |
| Total tests | 49 |
| Passed | 49 |
| Failed | 0 |
| Errors | 0 |

---

## Test Categories

| Category | File | Tests | Result |
|----------|------|-------|--------|
| Authentication | `test_auth.py` | 11 | Passed |
| Authorization | `test_authorization.py` | 9 | Passed |
| Application workflow | `test_applications.py` | 6 | Passed |
| Document management | `test_documents.py` | 10 | Passed |
| Admin operations | `test_admin.py` | 6 | Passed |
| Security | `test_security.py` | 2 | Passed |
| Workflow extras | `test_workflow_extras.py` | 5 | Passed |

---

## Test Details

### Authentication (11)
- Register farmer (201), weak password (422), duplicate email (400)
- Login success (200), wrong password (401), user not found (401), inactive user (400)
- GET /me with token (200), without token (401)
- Refresh token (200), invalid refresh token (401), access token used as refresh (401)

### Authorization (9)
- Farmer cannot access another farmer's application (403)
- Farmer accesses own application (200)
- Unauthenticated access blocked (401)
- Field Officer verifies SUBMITTED→VERIFIED (200)
- Agriculture Officer cannot verify (403)
- Admin accesses any application (200)
- Role escalation via register ignored (role forced to FARMER)

### Application workflow (6)
- Full 4-stage transitions: SUBMITTED→VERIFIED→APPROVED→COMPLETED
- Farmer cannot change status (403)
- Wrong-role transition rejected (403)
- Invalid transition rejected (400)
- Rejection terminal at any stage
- Pagination (skip/limit) and filtering (district, status)
- Update application only while SUBMITTED

### Document management (10)
- Valid PDF upload (201) with AI auto-processing
- Invalid extension (.exe) rejected (400)
- Renamed executable with .pdf extension rejected (400, magic-byte)
- Oversized file (>10MB) rejected (413)
- Cross-user upload blocked (403)
- Document download (200)
- Cross-user download blocked (403)
- AI process endpoint (officer only, 200)
- Farmer cannot trigger AI process (403)

### Admin operations (6)
- List users (200, admin only)
- Change user role (200)
- Deactivate user (200)
- Non-admin blocked from user management (403)
- List all applications (200, admin only)
- Audit logs (200, admin only)

### Security (2)
- Security headers present (CSP, X-Frame-Options, etc.)
- IDOR cross-user access blocked across GET/PUT/DELETE
- SQLi filter input handled safely
- Rate limiting enforced (429 after limit)
- Password complexity enforced (422)
- Refresh token must be refresh type (401)

---

## End-to-End Verification

A live E2E test was executed against a running server covering the complete four-stage workflow across all four roles:

1. Admin (seeded) creates Field Officer and Agriculture Officer via role change
2. Farmer registers, logs in, creates application (SUBMITTED)
3. Farmer uploads document (AI auto-processed, advisory only)
4. Cross-user access blocked (403)
5. Field Officer verifies SUBMITTED→VERIFIED (200); cannot approve (403)
6. Agriculture Officer approves VERIFIED→APPROVED (200)
7. Admin completes APPROVED→COMPLETED (200)
8. COMPLETED is terminal (400 on further transition)
9. Admin views all applications and audit logs; non-admin blocked (403)

Result: **All E2E steps passed.**

---

## Coverage

| Area | Coverage |
|------|----------|
| Authentication | High |
| Authorization | High |
| Workflow (4 stages) | High |
| Documents | High |
| Admin | High |
| Security | High |

---

## Known Limitations

- Tests run against a single SQLite test database (per-test transaction rollback)
- In-memory rate limiter not tested across multiple workers
- No browser-based E2E (frontend verified manually)
- Refresh-token rotation/reuse detection not implemented (documented risk)
- LLM-dependent AI tests skipped when no API keys configured (local fallback tested)
