# Architecture, Schema & Security Reference

**Repository:** `[https://github.com/sohampycode-hub/triage-system](https://github.com/sohampycode-hub/triage-system)`  
**Stack:** FastAPI (async), SQLAlchemy (`asyncpg`), PostgreSQL, Next.js (App Router), TypeScript, Tailwind CSS

---

## 1. End-to-End Request & Event Flow

```mermaid
sequenceDiagram
    autonumber
    participant Staff as Staff (Reception / Nurse / Doctor / Admin)
    participant FE as Next.js Frontend
    participant BE as FastAPI Backend
    participant DSA as Heap + 14-Factor Scorer + Undo Stack
    participant DB as PostgreSQL (triage_db)
    participant WS as WebSocket (/api/v1/triage/ws)

    Staff->>FE: Authenticate & submit clinical action
    FE->>BE: REST request with HttpOnly session cookie
    BE->>BE: Verify JWT + Role (RBAC) + Audit middleware
    BE->>DSA: Score patient / update vitals / age / pop / assign / undo
    BE->>DB: Persist encrypted PHI, vitals, scores & audit events
    BE->>WS: Broadcast QUEUE_UPDATED / OPERATIONS_UPDATED
    WS-->>FE: Push live update to command view & activity ticker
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

```mermaid
erDiagram
    users ||--o{ user_sessions : owns
    users ||--o{ audit_events : triggers
    patients ||--o{ vital_logs : has
    patients ||--o{ triage_scores : evaluated_by
    doctors ||--o{ patients : assigned_to
    treatment_bays ||--o{ patients : occupies

    users {
        uuid id PK
        string email UK
        string full_name
        string role
        string password_hash
        string totp_secret_enc
        bool mfa_enabled
        bool is_active
    }

    user_sessions {
        uuid id PK
        uuid user_id FK
        string refresh_token_hash
        datetime expires_at
        bool revoked
    }

    patients {
        uuid id PK
        string patient_token UK
        int arrival_sequence UK
        string full_name_enc
        string phone_enc
        string national_id_enc
        string address_enc
        int age_years
        string sex
        json existing_conditions
        string workflow_status
        uuid assigned_doctor_id FK
        uuid assigned_bay_id FK
        datetime arrived_at
    }

    vital_logs {
        uuid id PK
        uuid patient_id FK
        int spo2
        int heart_rate
        int systolic_bp
        int diastolic_bp
        int respiratory_rate
        float temperature_c
        string consciousness_avpu
        int pain_score
        string chief_complaint
        int chief_complaint_severity
        int resource_demand_level
        datetime recorded_at
    }

    triage_scores {
        uuid id PK
        uuid patient_id FK
        float priority_score
        float base_score
        float aging_bonus
        bool red_flag_override
        json red_flag_reasons
        json factor_breakdown
        datetime calculated_at
    }

    doctors {
        uuid id PK
        string doctor_code UK
        string display_name
        string specialty
        bool is_available
    }

    treatment_bays {
        uuid id PK
        string bay_code UK
        string bay_type
        int capacity_tier
        bool is_operational
        bool is_occupied
    }

    audit_events {
        uuid id PK
        uuid actor_user_id FK
        string action
        string resource_type
        string resource_id
        json details
        datetime created_at
    }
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