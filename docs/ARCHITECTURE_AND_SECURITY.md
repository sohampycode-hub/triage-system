# Emergency Triage Management System — Architecture, Schema & Security Reference

## 1. System Overview
- **Backend:** FastAPI + SQLAlchemy (async) + `asyncpg` on PostgreSQL (`triage_db`).
- **Frontend:** Next.js (App Router) + TypeScript + Tailwind CSS across `/`, `/login`, `/reception`, `/nurse`, `/doctor`, and `/admin`.
- **Real-Time Channel:** WebSocket endpoint at `/api/v1/triage/ws` broadcasting queue and operations updates, paired with live analytics and the clinical activity ticker.

## 2. Core Data Structures & Triage Engine
- **Hash-Indexed Max-Heap (`HashIndexedMaxHeap`):** Maintains active waiting patients in priority order (`O(log n)` push/pop/update) with an `O(1)` hash-map lookup by `patient_token` so vitals updates and aging ticks reprioritize in-place without scanning or duplicating entries.
- **14-Factor Triage Score & Red-Flag Overrides:** Evaluates clinical vitals, complaint severity, patient age, existing conditions, resource demand, wait time, and environmental/transit risk, applying red-flag overrides when critical physiological thresholds are breached.
- **Wait-Time Aging Loop (`AgingLoopRunner` / `apply_aging_tick`):** Periodically or on-demand advances `wait_minutes`, recalculates aging bonuses, and re-sorts affected queue entries.
- **Clinical Action Timeline & Undo Stack (`ClinicalTimelineLog` / `ClinicalUndoStack`):** Records chronological clinical events and supports LIFO undo for reversible operations (`PATIENT_INTAKE`, `VITALS_UPDATE`, `PRIORITY_OVERRIDE`, `QUEUE_POP`, `RESOURCE_ASSIGNMENT`).

## 3. Relational Schema (PostgreSQL)
- `users` & `user_sessions`: Staff accounts, hashed passwords (`bcrypt`), encrypted TOTP secrets (`totp_secret_enc`), MFA flags, roles (`ADMIN`, `DOCTOR`, `TRIAGE_NURSE`, `RECEPTION`), and refresh session tracking.
- `patients`: Encrypted PII (`full_name_enc`, `phone_enc`, `national_id_enc`, `address_enc`), unique `patient_token` (`TRG-XXXXX`), unique `arrival_sequence`, `workflow_status`, and doctor/bay foreign keys.
- `vital_logs` & `triage_scores`: Append-only clinical observations, priority/base/aging scores, red-flag reasons, and `factor_breakdown` JSON payloads.
- `doctors` & `treatment_bays`: Clinician profiles/specialties/availability and treatment bays with `bay_type`, `capacity_tier`, operational state, and occupancy state.
- `audit_events`: Immutable audit trail of intake, vitals updates, queue dispatches, undos, and decrypted PHI chart accesses.

## 4. Security & External Integrations
- **Authentication & RBAC:** JWT + `HttpOnly` cookie sessions, TOTP MFA verification step, and 4-role route/endpoint enforcement (`ADMIN`, `DOCTOR`, `TRIAGE_NURSE`, `RECEPTION`).
- **Field-Level Encryption & PII Abstraction:** Sensitive identity fields are encrypted before database persistence, while DSA scoring operates on abstracted non-PII `AbstractedPatientContext` structures.
- **Production Secret Guard:** `Settings.validate_production_secrets` in `backend/app/core/config.py` blocks default/weak `JWT_SECRET_KEY` and `ENCRYPTION_MASTER_KEY` values when `APP_ENV` is `production`, `prod`, or `staging`.
- **External Live APIs:** Fetches live weather/environmental context via Open-Meteo and transit ETA via OSRM with configurable timeout (`EXTERNAL_API_TIMEOUT_SECONDS`).