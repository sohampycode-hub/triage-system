# Emergency Triage Management System — Demo Runbook & Release Readiness

## 1. Start Services (Local Development)
1. **Backend (FastAPI + PostgreSQL):**
   - Ensure PostgreSQL is running and `.env` is configured.
   - In `backend` with `.venv` active:
     `uvicorn app.main:app --reload --port 8000`
2. **Frontend (Next.js App Router):**
   - In `frontend`:
     `npm run dev`
   - Open `http://localhost:3000`.

## 2. Role Walkthrough (`RECEPTION`, `TRIAGE_NURSE`, `DOCTOR`, `ADMIN`)
- **Sign In & MFA (`/login`):** Sign in with staff credentials; if TOTP MFA is enabled for the account, retrieve the active code via `python scripts\get_totp.py <email>` in `backend` and complete verification.
- **Reception (`/reception`):** Register a patient with encrypted PII, vitals, and live Open-Meteo / OSRM telemetry; confirm a `TRG-XXXXX` token is issued.
- **Triage Nurse (`/nurse`):** Record follow-up vitals or advance wait-time aging (`advance_minutes`), confirming priority recalculation and red-flag detection in the queue.
- **Physician (`/doctor`):** Pop the highest-priority patient from the heap, inspect the decrypted PHI chart, review the 14-factor `ScoreBreakdownPanel`, assign a doctor and capacity-tiered bay, and release with a disposition status and optional handover note.
- **Admin (`/admin` & `/`):** Manage doctors and bays, inspect the clinical activity ticker and timeline events on `/`, and test LIFO undo on reversible actions.

## 3. Release Readiness Checks
- **Backend Automated Suite:** In `backend` (`.venv` active), run `pytest -v` and confirm all tests pass.
- **Frontend TypeScript, Route & Production Build:** In `frontend`, run:
  `npx tsc --noEmit`
  `node scripts\check-routes.mjs`
  `npm run build`
- **Container Config Check:** From repository root, run `docker compose config` and confirm zero errors.