# RythuSahayak (రైతుసహాయక్)

A bilingual (Telugu / English) workflow application for **subsidised seed distribution** to farmers, built for field and extension-level agriculture officers in Andhra Pradesh / Telangana.

> **Live demo:** https://rythusahayak-nsq9.onrender.com
>
> **Demo logins** (created when `SEED_DEMO_DATA=true`)
>
> | Role | Name | Email | Password |
> |---|---|---|---|
> | Farmer | Ravi Kumar | `farmer@rythusahayak.gov.in` | `Demo@12345` |
> | Field Officer | Lakshmi Devi | `field@rythusahayak.gov.in` | `Demo@12345` |
> | Agriculture Officer | Suresh Rao | `agri@rythusahayak.gov.in` | `Demo@12345` |
> | Admin | System Administrator | `admin@rythusahayak.gov.in` | as set in `ADMIN_PASSWORD` |
>
> **Verified account:** all demo accounts above are pre-verified (email verified) and active, so testers can log in immediately - no email confirmation is needed.
>
---

## Testing the demo (role by role)

The demo seed creates six applications, one in every state. Log out and back in as each role:

| Step | Login | What to do |
|---|---|---|
| 1 | Farmer | Open a **RETURNED** application, edit it and resubmit; upload a PDF; create a new application |
| 2 | Field Officer | Open a **SUBMITTED** application, click **Get AI advice**, then verify, return with a reason, or reject |
| 3 | Agriculture Officer | Open a **VERIFIED** application, get AI advice, then approve or return |
| 4 | Admin | Open an **APPROVED** application and complete distribution; check User Management and Audit Logs |
| 5 | Farmer | Reopen the same application: the History shows every officer action |

Toggle **EN / TE** in the navbar to test the Telugu UI. The submission order is: GitHub repository link, live URL, and login credentials for each role.

---

## 1. The problem

Every cropping season the Department of Agriculture disburses subsidised seed to small and marginal farmers. A farmer applies at the mandal (block) office with land records, identity proof and an income certificate. The file then moves physically between a **Field Officer** (verification), an **Agriculture Officer** (eligibility approval) and an **Admin** (allocation and distribution). Files are lost, the farmer travels repeatedly, and officers cannot tell which application is urgent. There is no reliable history of who did what.

**Who is affected**

- **Farmers** wait weeks for a 5 kg seed packet and often do not know where their file is.
- **Field officers** carry paper bundles to villages and re-verify the same details by hand.
- **Agriculture officers** approve without a clear, consolidated view.
- **Administrators** cannot reconcile allocation against demand.

**What this project does about it:** one shared digital file per application, a clear four-stage workflow, mandatory reasons for return/rejection, a permanent audit trail, and AI assistance that is always advisory only.

---

## 2. What the application does

RythuSahayak is a single-page web application served by a FastAPI backend. It has four roles and one workflow.

### Roles

| Role | What they can do |
|---|---|
| **Farmer** | Register, create an application, upload supporting documents, track status, correct and resubmit a returned application |
| **Field Officer** | Verify submitted applications, check documents, return for correction or reject with a reason |
| **Agriculture Officer** | Review verified applications, approve, return or reject |
| **Admin** | Finalise distribution, manage users, see all applications and the audit log |

> **Registration & roles:** public registration always creates a **Farmer** account. Officer and Admin roles are never self-selected - they are granted through the maker-checker flow (officer request + admin approval) or by an admin in User Management. This prevents privilege escalation.

### Workflow (4 stages + return loop)

```
                 return for correction (reason required)
                 ┌───────────────────────────────────────┐
                 ▼                                       │
SUBMITTED ──► VERIFIED ──► APPROVED ──► COMPLETED         │
 (farmer)     (field)      (agri)       (admin)           │
    │            │            │                           │
    └────────────┴────────────┴───────────────────────────┘
                 └──► RETURNED ──► (farmer edits) ──► SUBMITTED
                 └──► REJECTED (terminal, reason required)
```

- Every transition is validated **server-side**; a role cannot act outside its stage.
- `RETURNED` and `REJECTED` require a written reason. The reason is shown to the farmer and kept in history.
- A returned application can be edited, have new documents uploaded, and be resubmitted. The old history is never deleted.

### Screens

1. **Dashboard** – real counts by stage plus a "needs attention first" list. Priority is role-aware: a field officer sees `SUBMITTED` first, an agriculture officer sees `VERIFIED` first, an admin sees `APPROVED` first; oldest first within a status.
2. **Application detail** – farmer details, status, documents with AI findings, stage actions, and the full history table.
3. **Document upload** – PDF/JPG/PNG, max 10 MB, validated by extension, magic bytes and size.
4. **Admin** – user management, all applications, audit log.

The whole UI can be switched between **English and Telugu** from the navigation bar; the choice is remembered.

---

## 3. Where AI helps, and why

AI is used in exactly two places, and **the human always decides**. Nothing is auto-approved.

| Where | What the AI does | Why it helps the worker |
|---|---|---|
| **At each workflow stage** (`GET /applications/{id}/ai-advice`) | Builds a stage-specific prompt: missing information for a farmer, document/field discrepancies for a field officer, eligibility evidence for an agriculture officer, allocation inconsistencies for an admin. | The officer gets a concise second opinion without copying data between screens. |
| **On document upload** (PDF text extraction + optional LLM) | Extracts text from the uploaded PDF/image, compares farmer name, village, district and seed type against the application, and lists findings with a confidence score. | Catches mismatched or unreadable documents **before** the farmer leaves the office. |

**Design guardrails**

- Every AI response is labelled *advisory only*.
- If no LLM key is configured or the quota is exhausted, the app says so and the workflow continues. AI never blocks a decision.
- Prompts are built with a small, explicit context and personal data is redacted before sending to a third-party model (`app/services/llm/redaction.py`).
- Only free-tier providers are supported (Gemini, Groq, OpenRouter `:free` models). There is no paid fallback.

---

## 4. How I would measure impact

| Goal | Metric | How to measure |
|---|---|---|
| Faster decisions | Median days from `SUBMITTED` to `COMPLETED` | `updated_at`/audit timestamps per application |
| Less farmer travel | Repeat visits per application | Returned count + resubmission events |
| Better file quality | % of applications returned for correction | `RETURNED` / total, by reason |
| Officer workload | Pending items per officer and age of oldest item | Dashboard counts + `age_days` |
| Transparency | Applications with a complete history | Audit rows per application |
| Adoption | Weekly active officers, applications per officer | Audit log by user and action |

**Why it should work:** the workflow mirrors the real paper process instead of inventing a new one, every action is one screen with a mandatory reason, and the dashboard answers the only question a field worker asks in the morning: *"what should I do first?"*. Because the app is bilingual and works without AI, it remains usable when connectivity or the model is unavailable.

---

## 5. Authentication & identity

- **JWT** access + refresh tokens; Argon2 password hashing.
- **Login lockout**: 5 failed attempts locks the account for 15 minutes (configurable).
- **Session revocation**: a password reset bumps a token version, invalidating old tokens.
- **Email verification**: token links, hashed at rest, with expiry. Toggle enforcement with `REQUIRE_EMAIL_VERIFICATION`.
- **Password reset**: single-use, expiring links; generic response so emails cannot be enumerated.
- **Role-based access control** plus resource ownership checks.
- **Officer onboarding (maker-checker)**: public registration always creates a farmer. A farmer with a *verified* government email (`GOV_EMAIL_DOMAINS`, e.g. `@ap.gov.in`) can request an officer role from the Profile page; an admin reviews the request (employee ID, department) and approves or rejects it. A role is never self-granted, and every decision is audited.

Email is optional and free by default: without SMTP the messages are logged to the console. With `DEMO_MODE=true`, the API also returns the verification link so an evaluator can test the flow end to end without a provider.

**Free setup options:** any free SMTP account works for real email (e.g. Brevo's free tier, a Gmail app password, or Resend) via `SMTP_HOST`/`SMTP_USERNAME`/`SMTP_PASSWORD`. The project is configured for Brevo's free SMTP tier (300 emails/day) in the demo environment. The same verification endpoints work for every role (farmer, field officer, agriculture officer, admin).

---

## 6. Main technical decisions

| Decision | Choice | Reason |
|---|---|---|
| Backend | **FastAPI + SQLAlchemy 2** | Typed schemas, automatic OpenAPI docs, easy dependency injection for RBAC |
| Database | **SQLite** (dev/demo), PostgreSQL-ready URL | Zero-ops for an assignment deployment; the ORM layer is portable |
| Auth | **JWT** access + refresh, Argon2 password hashing | Stateless API, strong password hashing |
| Authorisation | Role dependencies + resource ownership checks | Farmers only see their own files; officers see the queue |
| Frontend | **Vanilla JS SPA** + Tailwind, served by FastAPI | No build step, small surface, easy to deploy as one container |
| Localisation | Lightweight `i18n.js` (Telugu + English) | Every label is translatable without a framework |
| AI | Provider abstraction (Gemini/Groq/OpenRouter) + local fallback | Free tier only, swappable, never blocks the workflow |
| Files | Random UUID names outside the web root, authenticated download | No guessable URLs; documents never publicly served |
| History | Append-only `audit_logs` table | Full traceability of every status change, upload and resubmission |
| Tests | **pytest** + FastAPI TestClient, isolated SQLite DB | 76 tests across auth, RBAC, workflow, documents, admin, security |

**Security highlights:** rate-limited login, security headers/CSP, magic-byte upload checks, role validation, cross-user access tests, no default admin password, `.env` excluded from git.

---

## 7. Run it locally

### Requirements
- Python 3.12+
- (Optional) Tesseract OCR for scanned images
- (Optional) A free LLM key for AI advice

### Steps

```bash
cd backend
python -m venv venv
# Windows
venv\Scripts\activate
# Linux / macOS
# source venv/bin/activate

pip install -r requirements.txt

# create your environment file
copy .env.example .env        # Windows
# cp .env.example .env       # Linux / macOS
```

Edit `backend/.env` and set at least:

```env
SECRET_KEY=<a long random string>
ADMIN_EMAIL=admin@rythusahayak.gov.in
ADMIN_PASSWORD=<a strong password>
# optional
SEED_DEMO_DATA=true
DEMO_PASSWORD=Demo@12345
GROQ_API_KEY=<your free key>
```

Run the app:

```bash
python run.py
# or
uvicorn app.main:app --reload --port 8000
```

Open **http://localhost:8000** – the backend serves both the API and the SPA. API docs: **http://localhost:8000/docs**.

The database and tables are created automatically on first start. If you prefer Alembic:

```bash
python -m alembic upgrade head
```

### Tests

```bash
cd backend
pytest
```

Expected: **76 passed**. Tests use a separate `test_rythusahayak.db` that is created and removed automatically.

### Deploy

A `Dockerfile` and `render.yaml` are included. On Render: create a **Blueprint** from this repository, or create a Docker web service manually. Set `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, the SMTP settings (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`) and (optionally) `SEED_DEMO_DATA=true`, `DEMO_PASSWORD`, `GROQ_API_KEY`. The app listens on `$PORT`.

> Note: the free Render plan has an ephemeral filesystem. The database and uploads reset on redeploy; demo data is re-seeded automatically when `SEED_DEMO_DATA=true`. For a persistent deployment, mount a disk and point `DATABASE_URL` and `UPLOAD_DIR` at it, or use PostgreSQL.

---

## 8. Project structure

```
RythuSahayak/
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/   # auth, applications, documents, dashboard, admin, users
│   │   ├── core/              # config, security, rate limiting
│   │   ├── schemas/           # Pydantic request/response models
│   │   ├── services/          # document extraction, LLM providers, workflow AI
│   │   └── main.py            # FastAPI app, middleware, SPA serving, seeding
│   ├── database/              # engine and session
│   ├── models/                # User, Application, Document, AuditLog
│   ├── tests/                 # 76 pytest tests
│   ├── alembic/               # migrations
│   └── demo_data.py           # optional evaluator demo data
├── frontend/                  # index.html, app.js, api.js, i18n.js (Telugu/English), style.css
├── Dockerfile
├── render.yaml
└── README.md
```

---

## 9. Using PostgreSQL instead of SQLite

SQLite is the zero-setup default for the demo. The code is database-agnostic (SQLAlchemy); to run on PostgreSQL:

```env
DATABASE_URL=postgresql+psycopg2://user:password@host:5432/rythusahayak
```

Then run `python -m alembic upgrade head` (the `psycopg2-binary` driver is in `requirements.txt`). Free managed options: Render Postgres (free tier) or Neon (free tier). PostgreSQL gives persistent storage across redeploys and multiple workers.

---

## 10. Known limitations

- SQLite is used for the demo; use PostgreSQL for multi-worker production.
- The rate limiter is in-process (per worker).
- JWT is stored in `localStorage` (standard SPA trade-off; CSP is enabled).
- OCR of scanned images needs the Tesseract binary; PDF text extraction works without it.
- AI advice depends on a free-tier quota; the app degrades gracefully.
- No MFA yet; an email provider is optional (console logging by default).
