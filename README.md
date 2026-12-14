# Emergency Triage Management System

[![Repo](https://img.shields.io/badge/GitHub-sohampycode--hub%2Ftriage--system-0f172a?logo=github)](https://github.com/sohampycode-hub/triage-system)
[![Backend](https://img.shields.io/badge/Backend-FastAPI%20%7C%20SQLAlchemy%20Async%20%7C%20PostgreSQL-38bdf8)](#tech-stack)
[![Frontend](https://img.shields.io/badge/Frontend-Next.js%20App%20Router%20%7C%20TypeScript%20%7C%20Tailwind-10b981)](#tech-stack)
[![Status](https://img.shields.io/badge/Roadmap-35%2F35%20Phases%20Complete-f59e0b)](#roadmap-status)

A full-stack **Emergency Triage Management System** engineered for real-time emergency department prioritization, explainable 14-factor clinical scoring, wait-time aging, reversible clinical actions (LIFO undo stack), field-level PHI encryption, TOTP multi-factor authentication, 4-role RBAC, and live WebSocket telemetry.

---

## System Architecture Graph

```text

+-------------------------------------------------------------------+
|                  Next.js App Router (Frontend)                    |
|  / (Live Command & Ticker)   /login (Auth & TOTP MFA)             |
|  /reception (Intake & APIs)  /nurse (Vitals & Aging)              |
|  /doctor (Chart & Bays)      /admin (Ops, Timeline & Undo)        |
+---------------------------------+---------------------------------+
                                  |
                     REST + Cookies + WebSocket
                                  v
+-------------------------------------------------------------------+
|                   FastAPI Backend (/api/v1)                       |
|  [Auth, JWT Cookies, TOTP & RBAC]  [Triage Service & Runtime]     |
|  [HashIndexedMaxHeap O(log n)]     [14-Factor Scorer & Red Flags] |
|  [Wait-Time Aging Loop]            [Timeline Log & LIFO Undo]     |
|  [WebSocket Broadcaster (/api/v1/triage/ws)]                      |
+-----------------+-------------------------------+-----------------+
                  |                               |
     Async SQLAlchemy (asyncpg)              Live Telemetry
                  v                               v
   +------------------------------+   +---------------------------+
   |  PostgreSQL (triage_db)      |   |  Open-Meteo & OSRM APIs   |
   +------------------------------+   +---------------------------+
   
```

## Tech Stack

| Layer | Technologies | Responsibility |
| :--- | :--- | :--- |
| **Backend API** | Python, FastAPI, Uvicorn, Pydantic v2 | Async REST endpoints, WebSocket streaming, RBAC guards, audit logging |
| **Database & ORM** | PostgreSQL, SQLAlchemy (async), `asyncpg`, Alembic | Persistent storage (`triage_db`), encrypted PHI columns, schema migrations |
| **Triage Engine (DSA)** | Custom `HashIndexedMaxHeap`, 14-factor scorer, aging tick, timeline & LIFO undo | Real-time priority ordering, red-flag overrides, wait-time starvation prevention, reversible actions |
| **Security** | `bcrypt`, JWT (`HttpOnly` cookies), TOTP MFA (`pyotp`), field-level encryption | Credential hashing, session management, 2FA verification, encrypted PII at rest |
| **Frontend UI** | Next.js (App Router), React, TypeScript, Tailwind CSS | Role-aware consoles, explainable score panel, WebSocket activity ticker |
| **External Telemetry** | Open-Meteo, OSRM | Environmental/weather conditions and driving distance/ETA context |
| **Containerization** | Docker, Docker Compose (`docker-compose.yml`) | Local & containerized multi-service orchestration (`db`, `backend`, `frontend`) |

---

## Repository Structure Tree

```text
triage-system/
├── .env.example
├── .gitignore
├── docker-compose.yml
├── README.md
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── alembic/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── core/
│   │   │   └── config.py
│   │   ├── dsa/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── security/
│   │   └── services/
│   ├── scripts/
│   │   └── get_totp.py
│   └── tests/
│       └── test_auth_session.py
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── next.config.ts (or .mjs)
│   ├── app/
│   │   ├── page.tsx
│   │   ├── login/page.tsx
│   │   ├── reception/page.tsx
│   │   ├── nurse/page.tsx
│   │   ├── doctor/page.tsx
│   │   └── admin/page.tsx
│   ├── components/
│   │   ├── ClinicalActivityTicker.tsx
│   │   ├── RoleGuardShell.tsx
│   │   └── ScoreBreakdownPanel.tsx
│   ├── lib/
│   │   ├── api.ts
│   │   ├── auth.ts
│   │   └── types.ts
│   └── scripts/
│       └── check-routes.mjs
└── docs/
    ├── ARCHITECTURE_AND_SECURITY.md
    ├── DEMO_RUNBOOK.md
    └── PROJECT_STATE.md
```

---

## Clinical Roles & Consoles

| Role | Primary Route | Key Capabilities |
| :--- | :--- | :--- |
| `RECEPTION` | `/reception` | Register new patients (`TRG-XXXXX`), encrypt PII, view Open-Meteo & OSRM context |
| `TRIAGE_NURSE` | `/nurse` | Log clinical vitals, trigger wait-time aging ticks, observe dynamic heap reprioritization |
| `DOCTOR` | `/doctor` | Pop highest-priority patient, inspect decrypted PHI chart, view 14-factor breakdown, assign specialty doctor & capacity-tiered bay, release with disposition & handover note |
| `ADMIN` | `/admin` | Manage doctors and bays, inspect timeline events, execute LIFO undo on reversible clinical actions |

---

## Quick Start (Local Development)

### 1. Backend Setup
```bash
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Run backend tests:
```bash
pytest -v
```

### 2. Frontend Setup
```bash
cd frontend
npm install
npx tsc --noEmit
node scripts/check-routes.mjs
npm run build
npm run dev
```

### 3. Docker Compose
```bash
cd C:\Projects\triage-system
copy .env.example .env
docker compose config
docker compose up --build
```

---

## Roadmap Status & Documentation

All **35 phases** of the development roadmap are complete (`docs/PROJECT_STATE.md`).

- **Architecture, Schema & Security Reference:** [`docs/ARCHITECTURE_AND_SECURITY.md`](docs/ARCHITECTURE_AND_SECURITY.md)
- **End-to-End Demo Runbook:** [`docs/DEMO_RUNBOOK.md`](docs/DEMO_RUNBOOK.md)
- **Project Phase Log:** [`docs/PROJECT_STATE.md`](docs/PROJECT_STATE.md)