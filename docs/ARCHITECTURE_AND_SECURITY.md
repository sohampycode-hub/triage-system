# Architecture, Schema & Security Reference

**Repository:** `[https://github.com/sohampycode-hub/triage-system](https://github.com/sohampycode-hub/triage-system)`  
**Stack:** FastAPI (async), SQLAlchemy (`asyncpg`), PostgreSQL, Next.js (App Router), TypeScript, Tailwind CSS

---

## 1. End-to-End Request & Event Flow

```text

Staff (Reception / Nurse / Doctor / Admin)
   |
   |  1. Authenticate & submit clinical action
   v
Next.js Frontend
   |
   |  2. REST request with HttpOnly session cookie
   v
FastAPI Backend
   |  |-- 3. Verify JWT + Role (RBAC) + Audit middleware
   |  |-- 4. Run DSA logic (Heap / 14-Factor Scorer / Aging / Undo)
   |  |-- 5. Persist encrypted PHI, vitals, scores & audit events ---> PostgreSQL (triage_db)
   |  +-- 6. Broadcast QUEUE_UPDATED / OPERATIONS_UPDATED ------------> WebSocket (/api/v1/triage/ws)
   v
Live Command View & Clinical Activity Ticker update in real time

```

---

## 2. Core Data Structures & Triage Engine

### 2.1 `HashIndexedMaxHeap`
- **Priority Ordering:** Keeps `WAITING` patients ordered so the highest-acuity / highest-priority patient is always at the root (`O(1)` peek, `O(log n)` pop/push).
- **Hash Index Map:** Maps `patient_token` (`TRG-XXXXX`) to heap position (`O(1)` lookup), allowing in-place priority updates (`update_priority` / `remove`) when vitals change or wait-time aging ticks run without rebuilding or duplicating entries.

### 2.2 14-Factor Triage Scoring & Red-Flag Overrides
Each triage evaluation computes:
- **`base_score`**: Weighted combination of clinical acuity signals across 14 physiological, complaint, demographic, comorbidity, resource-demand, wait, and contextual factors.
- **`aging_bonus`**: Time-dependent bonus accrued as `wait_minutes` increases so lower-acuity waiting patients steadily advance rather than waiting indefinitely.
- **`priority_score`**: Combined score driving queue rank (`base_score + aging_bonus`, subject to red-flag priority rules).
- **`red_flag_override` & `red_flag_reasons`**: Flags critical physiological/clinical conditions requiring immediate escalation and surfaces exact reasons in the queue and `ScoreBreakdownPanel`.
- **`factor_breakdown`**: Structured per-factor weights/values exposed in the Physician Console for clinical transparency.

### 2.3 Clinical Timeline & LIFO Undo Stack
- **Timeline Log (`ClinicalTimelineLog`):** Chronological record of clinical and operational actions (`PATIENT_INTAKE`, `VITALS_UPDATE`, `PRIORITY_OVERRIDE`, `QUEUE_POP`, `RESOURCE_ASSIGNMENT`, `RESOURCE_RELEASE`, etc.).
- **Undo Stack (`ClinicalUndoStack`):** Last-In, First-Out stack enabling administrators to revert reversible actions and re-synchronize database and heap state.

---

## 3. Relational Database Schema (`triage_db`)
```text

users (id, email, full_name, role, password_hash, totp_secret_enc, mfa_enabled, is_active)
  |-- 1:N --> user_sessions (id, user_id, refresh_token_hash, expires_at, revoked)
  +-- 1:N --> audit_events (id, actor_user_id, action, resource_type, resource_id, details, created_at)

doctors (id, doctor_code, display_name, specialty, is_available)
  +-- 1:N --> patients.assigned_doctor_id

treatment_bays (id, bay_code, bay_type, capacity_tier, is_operational, is_occupied)
  +-- 1:N --> patients.assigned_bay_id

patients (id, patient_token, arrival_sequence, full_name_enc, phone_enc, national_id_enc,
          address_enc, age_years, sex, existing_conditions, workflow_status,
          assigned_doctor_id, assigned_bay_id, arrived_at)
  |-- 1:N --> vital_logs (id, patient_id, spo2, heart_rate, systolic_bp, diastolic_bp,
  |                       respiratory_rate, temperature_c, consciousness_avpu, pain_score,
  |                       chief_complaint, chief_complaint_severity, resource_demand_level, recorded_at)
  +-- 1:N --> triage_scores (id, patient_id, priority_score, base_score, aging_bonus,
                          red_flag_override, red_flag_reasons, factor_breakdown, calculated_at)

```

---

## 4. Security Architecture

| Security Layer | Implementation | Purpose |
| :--- | :--- | :--- |
| **Password Hashing** | `bcrypt` | Protects staff credentials against offline brute-force or rainbow-table attacks |
| **Session & Token Handling** | JWT + `HttpOnly` cookies (`ACCESS_COOKIE_NAME`, `REFRESH_COOKIE_NAME`, `MFA_COOKIE_NAME`) | Prevents token exposure to client-side JavaScript (`XSS`) and manages refresh/MFA challenges |
| **TOTP MFA** | `pyotp` challenge flow + `backend/scripts/get_totp.py` helper | Adds a second time-based factor (`30s` window) for staff authentication |
| **4-Role RBAC** | `ADMIN`, `DOCTOR`, `TRIAGE_NURSE`, `RECEPTION` | Enforces least-privilege access on backend routes and frontend consoles (`RoleGuardShell`) |
| **Field-Level PII Encryption** | Encrypted columns on `patients` (`full_name_enc`, `phone_enc`, `national_id_enc`, `address_enc`) | Keeps patient PII encrypted at rest; DSA scoring uses abstracted non-PII context |
| **Audit Trail** | `audit_events` + middleware/service logging | Tracks mutations and decrypted PHI chart accesses for accountability |
| **Environment Guard** | `Settings.validate_production_secrets` (`backend/app/core/config.py`) | Rejects default/weak `JWT_SECRET_KEY` or `ENCRYPTION_MASTER_KEY` when `APP_ENV` is `production`, `prod`, or `staging` |

---

## 5. External Telemetry Integrations

- **Open-Meteo:** Fetches live weather/environmental conditions (`OPEN_METEO_BASE_URL`) for intake and operational context.
- **OSRM:** Computes route distance and transit ETA (`OSRM_BASE_URL`) for incoming arrival context.
- **Timeouts & Resilience:** Configured via `EXTERNAL_API_TIMEOUT_SECONDS` so external network slowness does not block core triage operations.