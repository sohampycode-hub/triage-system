import importlib
import pkgutil
import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select

import app.models as models_pkg
from app.core.database import AsyncSessionLocal
from tests.conftest import act_as_role


def _resolve_model(class_name: str):
    if hasattr(models_pkg, class_name):
        return getattr(models_pkg, class_name)
    for _, mod_name, _ in pkgutil.iter_modules(models_pkg.__path__):
        mod = importlib.import_module(f"{models_pkg.__name__}.{mod_name}")
        if hasattr(mod, class_name):
            return getattr(mod, class_name)
    return None


Patient = _resolve_model("Patient")
TriageScore = _resolve_model("TriageScore") or _resolve_model("TriageScoreHistory")
VitalSign = (
    _resolve_model("VitalSign")
    or _resolve_model("VitalSigns")
    or _resolve_model("PatientVitals")
    or _resolve_model("VitalsLog")
)


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json().get("status") == "ok"


@pytest.mark.asyncio
async def test_unauthenticated_requests_rejected(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/triage/queue")
    assert resp.status_code in (401, 403)


@pytest.mark.asyncio
async def test_rbac_denies_reception_from_admin_and_chart(client: AsyncClient) -> None:
    await act_as_role(("ADMIN",), "RECEPTION")
    doc_resp = await client.post(
        "/api/v1/operations/doctors",
        json={
            "doctor_code": f"DOC-{uuid.uuid4().hex[:6].upper()}",
            "display_name": "Dr. Test Guard",
            "specialty": "Trauma",
            "is_available": True,
        },
    )
    assert doc_resp.status_code == 403

    await act_as_role(("DOCTOR", "TRIAGE_NURSE", "ADMIN"), "RECEPTION")
    chart_resp = await client.get("/api/v1/triage/patients/TRG-00001/chart")
    assert chart_resp.status_code == 403


@pytest.mark.asyncio
async def test_intake_heap_vitals_aging_analytics_and_undo(client: AsyncClient) -> None:
    created_tokens: list[str] = []

    try:
        # 1. Reception intake: standard patient first
        await act_as_role(("RECEPTION", "TRIAGE_NURSE", "ADMIN"), "RECEPTION")
        p1_resp = await client.post(
            "/api/v1/triage/intake",
            json={
                "full_name": "Test Standard Patient",
                "phone": "+91-9000000001",
                "age_years": 30,
                "sex": "M",
                "chief_complaint": "Mild sprain",
                "chief_complaint_severity": 3,
                "existing_conditions": [],
                "spo2": 99.0,
                "heart_rate": 76,
                "systolic_bp": 120,
                "diastolic_bp": 78,
                "respiratory_rate": 15,
                "temperature_c": 36.7,
                "consciousness_avpu": "A",
                "pain_score": 2,
                "resource_demand_level": 1,
                "environmental_risk_score": 5.0,
                "transit_eta_minutes": 10.0,
            },
        )
        assert p1_resp.status_code == 201
        token_standard = p1_resp.json()["patient_token"]
        created_tokens.append(token_standard)

        # 2. Critical red-flag patient intake should rank #1
        p2_resp = await client.post(
            "/api/v1/triage/intake",
            json={
                "full_name": "Test Critical Patient",
                "phone": "+91-9000000002",
                "age_years": 70,
                "sex": "F",
                "chief_complaint": "Severe hypoxia and chest pain",
                "chief_complaint_severity": 9,
                "existing_conditions": ["COPD"],
                "spo2": 85.0,
                "heart_rate": 136,
                "systolic_bp": 84,
                "diastolic_bp": 52,
                "respiratory_rate": 30,
                "temperature_c": 37.5,
                "consciousness_avpu": "V",
                "pain_score": 9,
                "resource_demand_level": 4,
                "environmental_risk_score": 15.0,
                "transit_eta_minutes": 8.0,
            },
        )
        assert p2_resp.status_code == 201
        token_critical = p2_resp.json()["patient_token"]
        created_tokens.append(token_critical)
        assert p2_resp.json()["red_flag_override"] is True

        # 3. Nurse checks queue order, advances wait time, and updates vitals
        await act_as_role(("ADMIN", "DOCTOR", "TRIAGE_NURSE", "RECEPTION"), "TRIAGE_NURSE")
        q_resp = await client.get("/api/v1/triage/queue?advance_minutes=10")
        assert q_resp.status_code == 200
        queue_items = q_resp.json()
        assert len(queue_items) >= 2
        assert queue_items[0]["patient_token"] == token_critical

        await act_as_role(("TRIAGE_NURSE", "DOCTOR", "ADMIN"), "TRIAGE_NURSE")
        v_resp = await client.post(
            f"/api/v1/triage/vitals/{token_standard}",
            json={
                "spo2": 86.0,
                "heart_rate": 132,
                "systolic_bp": 85,
                "diastolic_bp": 54,
                "respiratory_rate": 28,
                "temperature_c": 38.4,
                "consciousness_avpu": "V",
                "pain_score": 8,
                "chief_complaint_severity": 8,
                "resource_demand_level": 3,
            },
        )
        assert v_resp.status_code == 200
        assert v_resp.json()["red_flag_override"] is True

        # 4. Analytics & timeline & undo check
        await act_as_role(("ADMIN", "DOCTOR", "TRIAGE_NURSE", "RECEPTION"), "ADMIN")
        analytics_resp = await client.get("/api/v1/triage/analytics")
        assert analytics_resp.status_code == 200
        assert analytics_resp.json()["active_queue_count"] >= 2

        undo_resp = await client.post("/api/v1/triage/undo")
        assert undo_resp.status_code == 200
        assert undo_resp.json()["patient_token"] == token_standard
    finally:
        if created_tokens and Patient is not None:
            async with AsyncSessionLocal() as db:
                rows = (
                    await db.execute(
                        select(Patient.id).where(Patient.patient_token.in_(created_tokens))
                    )
                ).all()
                patient_ids = [r[0] for r in rows]
                if patient_ids:
                    if VitalSign is not None and hasattr(VitalSign, "patient_id"):
                        await db.execute(
                            delete(VitalSign).where(VitalSign.patient_id.in_(patient_ids))
                        )
                    if TriageScore is not None and hasattr(TriageScore, "patient_id"):
                        await db.execute(
                            delete(TriageScore).where(TriageScore.patient_id.in_(patient_ids))
                        )
                await db.execute(
                    delete(Patient).where(Patient.patient_token.in_(created_tokens))
                )
                await db.commit()