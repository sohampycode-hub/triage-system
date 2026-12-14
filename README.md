# Emergency Triage Management System

A full-stack Emergency Triage Management System built with FastAPI, SQLAlchemy (async), PostgreSQL, and Next.js (App Router, TypeScript, Tailwind CSS). Designed around real-time clinical prioritization, explainable triage scoring, role-based access control, field-level PII encryption, and live WebSocket telemetry.

## Core Architecture & DSA Engine

- Hash-Indexed Max-Heap (HashIndexedMaxHeap): Priority queue for active waiting patients supporting O(log n) insertion, extraction, and re-heapification with O(1) lookup by patient_token (TRG-XXXXX) during vitals updates and aging ticks.
- 14-Factor Triage Scorer & Red-Flag Overrides: Evaluates physiological vitals, complaint severity, age, comorbidities, resource demand, wait time, and environmental/transit risk, with red-flag overrides for critical physiological thresholds.
- Wait-Time Aging Loop (AgingLoopRunner / apply_aging_tick): Advances wait duration and dynamically recalculates aging bonuses so waiting patients do not get starved.
- Clinical Timeline & LIFO Undo Stack (ClinicalTimelineLog / ClinicalUndoStack): Tracks clinical actions chronologically and supports reversible state restoration.
- Live Telemetry & External APIs: Real-time WebSocket updates (/api/v1/triage/ws), clinical activity ticker, explainable score breakdowns, and live Open-Meteo + OSRM context.

## Security & Role-Based Access Control (RBAC)

- 4-Role RBAC: ADMIN, DOCTOR, TRIAGE_NURSE, and RECEPTION enforced on backend endpoints and frontend route guards.
- Auth & MFA: JWT + HttpOnly cookie sessions with TOTP multi-factor authentication (pyotp).
- Field-Level PII Encryption: Sensitive patient fields (full_name_enc, phone_enc, national_id_enc, address_enc) are encrypted at rest; DSA evaluation operates on non-PII AbstractedPatientContext objects.

## Project Structure

- backend/ - FastAPI app, async SQLAlchemy models & Alembic migrations, DSA/scoring/service layers, TOTP helper (scripts/get_totp.py), and pytest suite.
- frontend/ - Next.js App Router consoles (/, /login, /reception, /nurse, /doctor, /admin) and shared clinical components.
- docs/ - PROJECT_STATE.md, ARCHITECTURE_AND_SECURITY.md, and DEMO_RUNBOOK.md.
- docker-compose.yml & .env.example - Container orchestration and environment variable template.

## Local Setup

### 1. Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

Run backend tests:
pytest -v

### 2. Frontend
cd frontend
npm install
npx tsc --noEmit
npm run build
npm run dev

### 3. Docker Compose (Optional)
Copy .env.example to .env, set strong secrets for non-development environments, and run:
docker compose config
docker compose up --build

## Documentation

- Architecture, Schema & Security Reference: docs/ARCHITECTURE_AND_SECURITY.md
- End-to-End Demo Runbook: docs/DEMO_RUNBOOK.md
- Project Phase Log: docs/PROJECT_STATE.md