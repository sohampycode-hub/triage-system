# End-to-End Demo Runbook & Release Readiness

**Repository:** `[https://github.com/sohampycode-hub/triage-system](https://github.com/sohampycode-hub/triage-system)`

---

## 1. Environment & Service Startup

### Option A: Local Native Stack (PostgreSQL + FastAPI + Next.js)
1. Ensure PostgreSQL is running and `.env` is configured from `.env.example`.
2. Start the backend (`C:\Projects\triage-system\backend` with `.venv` active):
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
3. Start the frontend (`C:\Projects\triage-system\frontend`):
   ```bash
   npm run dev
   ```
4. Open `http://localhost:3000`.

### Option B: Docker Compose Stack
```bash
cd C:\Projects\triage-system
copy .env.example .env
docker compose config
docker compose up --build
```

---

## 2. Role-by-Role Clinical Walkthrough

```text

/login (Auth + TOTP MFA)
   |
   +---> /reception (Patient Intake + Open-Meteo & OSRM Telemetry)
   |        |
   |        v
   |     /nurse (Log Vitals + Wait-Time Aging Tick)
   |        |
   |        v
   |     /doctor (Pop Next + Decrypted Chart + 14-Factor Score + Bay/Doctor Assign & Release)
   |        |
   |        v
   |     /admin (Manage Doctors/Bays + Timeline + LIFO Undo)
   |
   +---> / (Live Priority Queue + Analytics + Clinical Activity Ticker)

```

1. **Authentication & TOTP MFA (`/login`):**
   - Sign in with a staff account.
   - If TOTP MFA is required, fetch the current 6-digit code and remaining window seconds in `backend`:
     ```bash
     python scripts/get_totp.py <staff-email>
     ```
   - Submit the TOTP code to complete session issuance.
2. **Reception Intake & External Telemetry (`/reception`):**
   - Submit a new patient intake record and verify live Open-Meteo and OSRM telemetry display.
   - Confirm a unique `TRG-XXXXX` token is created and appears in the active queue.
3. **Triage Nurse Vitals & Wait-Time Aging (`/nurse`):**
   - Log updated vitals or trigger an aging tick (`advance_minutes`) to verify `priority_score`, `aging_bonus`, and red-flag override updates.
4. **Physician Chart, 14-Factor Breakdown, Assignment & Release (`/doctor`):**
   - Pop the highest-priority patient or select a `TRG-XXXXX` token and load the decrypted PHI chart.
   - Inspect `ScoreBreakdownPanel` for `priority_score`, `base_score`, `aging_bonus`, `Triggered Red Flags`, and factor contributions.
   - Select a doctor (checking specialty) and treatment bay (checking type, capacity tier `T1-T5`, and demand tier warning), assign resources, and later release with disposition (`DISCHARGED`, `ADMITTED`, `TRANSFERRED`) plus an optional handover note.
5. **Live Command Ticker & Admin Operations (`/admin` and `/`):**
   - Watch real-time WebSocket events populate the `ClinicalActivityTicker` on `/`.
   - In `/admin`, manage doctors/bays, inspect timeline events, and test LIFO undo on reversible actions.

---

## 3. Release Readiness Verification Checklist

| Check | Command | Expected Result |
| :--- | :--- | :--- |
| **Backend Tests** | `pytest -v` (in `backend` with `.venv` active) | All tests pass (`0` failures) |
| **Frontend TypeScript** | `npx tsc --noEmit` (in `frontend`) | Exit code `0`, zero type errors |
| **Frontend Route Check** | `node scripts/check-routes.mjs` (in `frontend`) | All App Router routes report `OK` |
| **Frontend Production Build** | `npm run build` (in `frontend`) | Production Next.js build succeeds |
| **Docker Compose Config** | `docker compose config` (at repo root) | Resolved config prints with exit code `0` |

---

## 4. GitHub Push & Hygiene Check

Before pushing updates to `[https://github.com/sohampycode-hub/triage-system](https://github.com/sohampycode-hub/triage-system)`:
- Confirm `.gitignore` excludes `.env`, `.venv/`, `frontend/node_modules/`, and `frontend/.next/` while keeping `.env.example` tracked.
- Verify no real secrets or local database dumps are staged:
  ```bash
  git status
  git add .
  git commit -m "Upgrade README, architecture docs, and demo runbook with diagrams"
  git push -u origin main
  ```