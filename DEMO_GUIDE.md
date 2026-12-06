# Demo & Testing Guide

This is the 10-minute script to test every role and workflow stage. It also doubles as the walkthrough you can record for the optional video.

---

## 1. Start the app

```powershell
cd backend
.\venv\Scripts\Activate.ps1
$env:SEED_DEMO_DATA='true'
python run.py
```

Open **http://localhost:8000** and hard-refresh once with **Ctrl+Shift+R**.

> The demo seed is idempotent: it only creates data if the demo farmer has no applications yet.

---

## 2. Demo accounts

| Role | Email | Password |
|---|---|---|
| Farmer | `farmer@rythusahayak.gov.in` | `Demo@12345` |
| Field Officer | `field@rythusahayak.gov.in` | `Demo@12345` |
| Agriculture Officer | `agri@rythusahayak.gov.in` | `Demo@12345` |
| Admin (local) | `admin@rythusahayak.gov.in` | value of `ADMIN_PASSWORD` in `backend/.env` |
| Admin (deployed demo) | `admin@rythusahayak.gov.in` | `Demo@12345` |

**Admin menu only appears after logging in as an admin.** A farmer will never see it.

The seed creates six applications, one in each state:

| # | Status | Purpose |
|---|---|---|
| 1 | SUBMITTED | Field officer verification queue |
| 2 | VERIFIED | Agriculture officer approval queue |
| 3 | APPROVED | Admin distribution queue |
| 4 | RETURNED | Farmer correction/resubmission flow |
| 5 | COMPLETED | Finished example |
| 6 | REJECTED | Rejected example with reason |

---

## 3. Test script

### A. Farmer

Login: `farmer@rythusahayak.gov.in` / `Demo@12345`

1. **Dashboard** – total is 6. The **RETURNED** application should appear first with a "Needs your action" badge.
2. Open the **RETURNED** application – the return reason is shown.
3. Click **Edit & Resubmit** – change the quantity – save.
4. Click **Resubmit corrected application** – status goes back to **SUBMITTED**.
5. Open a **SUBMITTED** application – upload a small PDF as a Land Record.
6. Confirm the document shows an AI status/confidence and the **History** table shows `Document uploaded` with your name.
7. Create a new application – it appears as SUBMITTED on the dashboard.

Expected: the farmer can only see their own applications.

### B. Field Officer

Login: `field@rythusahayak.gov.in` / `Demo@12345`

1. Dashboard – **SUBMITTED** is first. Counts show the queue.
2. Open a SUBMITTED application – click **Get AI advice**. You should see advisory notes, provider/model, and the "advisory only" note. If AI is unavailable, you should see a clear message and the workflow still works.
3. Change status to **VERIFIED** → Save → confirm.
4. Open another SUBMITTED application → choose **RETURNED** → try to save with no reason (blocked) → add a reason → save.
5. Open another → **REJECTED** with a reason.
6. Open any application → History shows every action with the actor's name and timestamp.

### C. Agriculture Officer

Login: `agri@rythusahayak.gov.in` / `Demo@12345`

1. Dashboard – **VERIFIED** is first.
2. Open a VERIFIED application → **Get AI advice** → **APPROVED**.
3. On another one, try **RETURNED** with a reason.

### D. Admin

Login: `admin@rythusahayak.gov.in` / your admin password

1. The **Admin** menu is now visible: User Management, Audit Logs, All Applications.
2. Open an **APPROVED** application → **COMPLETED** (seed distribution).
3. **User Management** – change a test user's role, or deactivate a user. Try deactivating yourself: it is blocked.
4. **Audit Logs** – every action above should be listed.
5. **All Applications** – click View on any row.

### E. Cross-role history

After the officer actions, log out and log back in as the farmer. Open the same application – the history should show the officer's verify/return/reject actions.

### F. Telugu

Use the **EN / TE** toggle in the navbar. Check the dashboard, forms, status badges and history labels.

---

## 4. AI checks

- **Stage advice:** the "Get AI advice" button on each stage.
- **Document analysis:** upload a PDF with text that contains the farmer name/village. The AI compares it with the application details.
- If the LLM key is missing or the free quota is finished: the app says AI is unavailable and the workflow continues. That is intentional – AI is advisory and never blocks a decision.

---

## 5. Reset the demo data

Stop the server, then either:

```powershell
# Full reset (deletes all local data)
Remove-Item backend\rythusahayak.db
# restart with SEED_DEMO_DATA=true
```

or re-run the seed after deleting only the demo farmer's applications.

---

## 6. Deploy for 0 budget

1. Push the repo to GitHub (public).
2. On **Render** (free): New → Blueprint → select the repo. `render.yaml` creates a Docker web service.
3. Set `OPENROUTER_API_KEY` in the Render dashboard (free key from openrouter.ai). Never commit it.
4. Wait for the deploy, open the URL, and log in with the demo accounts.

Free-tier notes:
- The service sleeps after inactivity; the first request can take ~50 seconds.
- There is no persistent disk on the free plan, so the database resets on redeploy. With `SEED_DEMO_DATA=true` the demo data is recreated automatically.
- Alternatives with free tiers: Hugging Face Spaces (Docker), Koyeb, Railway trial.

---

## 7. Submission checklist

- [ ] GitHub repository link (public, or access given)
- [ ] Live URL
- [ ] Login credentials for farmer, field officer, agriculture officer, admin
- [ ] README in the repo
- [ ] Optional but recommended: 2–3 minute video walkthrough
- [ ] Reply in the Kenpath email thread before **Tuesday, 8 December 2026**

### Suggested 2–3 minute video script

1. **0:00–0:20** – The problem: paper seed-subsidy files, farmers travelling, officers with no priority view.
2. **0:20–0:50** – Farmer: dashboard, returned application, resubmit, upload document, history.
3. **0:50–1:30** – Field officer: priority queue, AI advice, verify/return/reject with reason.
4. **1:30–1:50** – Agriculture officer approves; admin completes and checks audit logs.
5. **1:50–2:10** – Telugu toggle.
6. **2:10–2:30** – Technical summary: FastAPI, SQLite/Postgres-ready, JWT/RBAC, AI advisory only, tests.
