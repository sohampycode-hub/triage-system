from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.user import User
from app.security.rbac import require_roles
from app.services.triage_service import (
    get_ordered_queue,
    get_patient_clinical_chart,
    get_triage_analytics,
    intake_patient,
    pop_highest_priority_patient,
    record_vitals_and_reprioritize,
    runtime_state,
    undo_last_action,
)

router = APIRouter(prefix="/triage", tags=["Triage Queue & Clinical Intake"])


class QueueWebSocketManager:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)

    async def broadcast(self, event: dict[str, Any]) -> None:
        stale: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_json(event)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws)


ws_manager = QueueWebSocketManager()


class PatientIntakeRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=140)
    phone: str | None = Field(default=None, max_length=32)
    age_years: int = Field(..., ge=0, le=125)
    sex: str = Field(..., min_length=1, max_length=16)
    chief_complaint: str = Field(..., min_length=2, max_length=400)
    chief_complaint_severity: int = Field(..., ge=1, le=10)
    existing_conditions: list[str] = Field(default_factory=list)
    spo2: float = Field(..., ge=0.0, le=100.0)
    heart_rate: int = Field(..., ge=0, le=260)
    systolic_bp: int = Field(..., ge=0, le=300)
    diastolic_bp: int = Field(..., ge=0, le=220)
    respiratory_rate: int = Field(..., ge=0, le=90)
    temperature_c: float = Field(..., ge=25.0, le=45.0)
    consciousness_avpu: str = Field(..., min_length=1, max_length=1)
    pain_score: int = Field(..., ge=0, le=10)
    resource_demand_level: int = Field(default=2, ge=1, le=5)
    environmental_risk_score: float = Field(default=0.0, ge=0.0, le=100.0)
    transit_eta_minutes: float = Field(default=0.0, ge=0.0, le=600.0)


class PatientIntakeResponse(BaseModel):
    patient_token: str
    status: str
    priority_score: float
    base_score: float
    aging_bonus: float
    red_flag_override: bool
    red_flag_reasons: list[str]


class VitalsUpdateRequest(BaseModel):
    spo2: float = Field(..., ge=0.0, le=100.0)
    heart_rate: int = Field(..., ge=0, le=260)
    systolic_bp: int = Field(..., ge=0, le=300)
    diastolic_bp: int = Field(..., ge=0, le=220)
    respiratory_rate: int = Field(..., ge=0, le=90)
    temperature_c: float = Field(..., ge=25.0, le=45.0)
    consciousness_avpu: str = Field(..., min_length=1, max_length=1)
    pain_score: int = Field(..., ge=0, le=10)
    chief_complaint_severity: int | None = Field(default=None, ge=1, le=10)
    resource_demand_level: int | None = Field(default=None, ge=1, le=5)


class VitalsUpdateResponse(BaseModel):
    patient_token: str
    previous_priority: float
    new_priority: float
    base_score: float
    aging_bonus: float
    red_flag_override: bool
    red_flag_reasons: list[str]


class QueueEntryResponse(BaseModel):
    rank: int
    patient_token: str
    priority_score: float
    red_flag_override: bool
    arrival_sequence: int
    age_years: int | None = None
    wait_minutes: float
    resource_demand_level: int
    red_flag_reasons: list[str]


class PopQueueResponse(BaseModel):
    patient_token: str
    priority_score: float
    red_flag_override: bool
    arrival_sequence: int
    wait_minutes: float
    red_flag_reasons: list[str]


class TimelineEventResponse(BaseModel):
    event_id: UUID
    timestamp: datetime
    patient_token: str
    action_type: str
    actor_id: str | None
    summary: str
    before_state: dict[str, Any]
    after_state: dict[str, Any]
    undone: bool


class UndoResponse(BaseModel):
    undone_action_type: str
    patient_token: str
    restored_state: dict[str, Any]


class TriageAnalyticsResponse(BaseModel):
    active_queue_count: int
    red_flag_queue_count: int
    average_priority_score: float
    average_wait_minutes: float
    max_wait_minutes: float
    workflow_status_counts: dict[str, int]
    doctors_total: int
    doctors_available: int
    bays_operational: int
    bays_occupied: int
    aging_loop_running: bool


@router.post(
    "/intake",
    response_model=PatientIntakeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_patient_intake(
    payload: PatientIntakeRequest,
    current_user: User = Depends(require_roles("RECEPTION", "TRIAGE_NURSE", "ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> PatientIntakeResponse:
    patient, score_res, token = await intake_patient(
        db,
        actor_user_id=current_user.id,
        full_name=payload.full_name,
        phone=payload.phone,
        age_years=payload.age_years,
        sex=payload.sex,
        chief_complaint=payload.chief_complaint,
        chief_complaint_severity=payload.chief_complaint_severity,
        existing_conditions=payload.existing_conditions,
        spo2=payload.spo2,
        heart_rate=payload.heart_rate,
        systolic_bp=payload.systolic_bp,
        diastolic_bp=payload.diastolic_bp,
        respiratory_rate=payload.respiratory_rate,
        temperature_c=payload.temperature_c,
        consciousness_avpu=payload.consciousness_avpu,
        pain_score=payload.pain_score,
        resource_demand_level=payload.resource_demand_level,
        environmental_risk_score=payload.environmental_risk_score,
        transit_eta_minutes=payload.transit_eta_minutes,
    )
    await ws_manager.broadcast(
        {
            "type": "QUEUE_UPDATED",
            "reason": "PATIENT_INTAKE",
            "patient_token": token,
            "priority_score": score_res.priority_score,
        }
    )
    return PatientIntakeResponse(
        patient_token=token,
        status=patient.workflow_status,
        priority_score=score_res.priority_score,
        base_score=score_res.base_score,
        aging_bonus=score_res.aging_bonus,
        red_flag_override=score_res.red_flag_override,
        red_flag_reasons=score_res.red_flag_reasons,
    )


@router.post("/vitals/{patient_token}", response_model=VitalsUpdateResponse)
async def update_patient_vitals(
    patient_token: str,
    payload: VitalsUpdateRequest,
    current_user: User = Depends(require_roles("TRIAGE_NURSE", "DOCTOR", "ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> VitalsUpdateResponse:
    normalized_token = patient_token.strip().upper()
    try:
        score_res, prev_p, new_p = await record_vitals_and_reprioritize(
            db,
            actor_user_id=current_user.id,
            patient_token=normalized_token,
            spo2=payload.spo2,
            heart_rate=payload.heart_rate,
            systolic_bp=payload.systolic_bp,
            diastolic_bp=payload.diastolic_bp,
            respiratory_rate=payload.respiratory_rate,
            temperature_c=payload.temperature_c,
            consciousness_avpu=payload.consciousness_avpu,
            pain_score=payload.pain_score,
            chief_complaint_severity=payload.chief_complaint_severity,
            resource_demand_level=payload.resource_demand_level,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    await ws_manager.broadcast(
        {
            "type": "QUEUE_UPDATED",
            "reason": "VITALS_UPDATE",
            "patient_token": normalized_token,
            "priority_score": new_p,
        }
    )
    return VitalsUpdateResponse(
        patient_token=normalized_token,
        previous_priority=prev_p,
        new_priority=new_p,
        base_score=score_res.base_score,
        aging_bonus=score_res.aging_bonus,
        red_flag_override=score_res.red_flag_override,
        red_flag_reasons=score_res.red_flag_reasons,
    )


@router.get("/queue", response_model=list[QueueEntryResponse])
async def list_triage_queue(
    advance_minutes: float = Query(default=0.0, ge=0.0, le=1440.0),
    current_user: User = Depends(require_roles("ADMIN", "DOCTOR", "TRIAGE_NURSE", "RECEPTION")),
    db: AsyncSession = Depends(get_db),
) -> list[QueueEntryResponse]:
    rows = await get_ordered_queue(
        db,
        advance_minutes=advance_minutes,
        actor_user_id=current_user.id if advance_minutes > 0.0 else None,
    )
    if advance_minutes > 0.0:
        await ws_manager.broadcast(
            {
                "type": "QUEUE_UPDATED",
                "reason": "AGING_TICK",
                "advance_minutes": advance_minutes,
            }
        )
    return [QueueEntryResponse.model_validate(r) for r in rows]


@router.post("/queue/pop-next", response_model=PopQueueResponse)
async def pop_next_patient(
    current_user: User = Depends(require_roles("DOCTOR", "TRIAGE_NURSE", "ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> PopQueueResponse:
    try:
        item = await pop_highest_priority_patient(db, actor_user_id=current_user.id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    await ws_manager.broadcast(
        {
            "type": "QUEUE_UPDATED",
            "reason": "QUEUE_POP",
            "patient_token": item["patient_token"],
        }
    )
    return PopQueueResponse.model_validate(item)


@router.get("/timeline", response_model=list[TimelineEventResponse])
async def get_timeline(
    patient_token: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(require_roles("ADMIN", "DOCTOR", "TRIAGE_NURSE", "RECEPTION")),
) -> list[TimelineEventResponse]:
    token_filter = patient_token.strip().upper() if patient_token else None
    events = runtime_state.timeline.list_events(patient_token=token_filter, limit=limit)
    return [TimelineEventResponse.model_validate(e, from_attributes=True) for e in events]


@router.post("/undo", response_model=UndoResponse)
async def undo_last_triage_action(
    current_user: User = Depends(require_roles("DOCTOR", "TRIAGE_NURSE", "ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> UndoResponse:
    try:
        res = await undo_last_action(db, actor_user_id=current_user.id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    await ws_manager.broadcast(
        {
            "type": "QUEUE_UPDATED",
            "reason": "UNDO_ACTION",
            "patient_token": res["patient_token"],
        }
    )
    return UndoResponse.model_validate(res)


@router.get("/analytics", response_model=TriageAnalyticsResponse)
async def fetch_triage_analytics(
    _: User = Depends(require_roles("ADMIN", "DOCTOR", "TRIAGE_NURSE", "RECEPTION")),
    db: AsyncSession = Depends(get_db),
) -> TriageAnalyticsResponse:
    data = await get_triage_analytics(db)
    return TriageAnalyticsResponse.model_validate(data)


@router.get("/patients/{patient_token}/chart")
async def fetch_patient_chart(
    patient_token: str,
    current_user: User = Depends(require_roles("DOCTOR", "TRIAGE_NURSE", "ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await get_patient_clinical_chart(
            db,
            actor_user_id=current_user.id,
            patient_token=patient_token,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.websocket("/ws")
async def triage_queue_websocket(websocket: WebSocket) -> None:
    await ws_manager.connect(websocket)
    try:
        snapshot = runtime_state.heap.snapshot_ordered()
        await websocket.send_json(
            {
                "type": "QUEUE_SNAPSHOT",
                "count": len(snapshot),
                "tokens": [e.patient_token for e in snapshot],
            }
        )
        while True:
            msg = await websocket.receive_text()
            if msg.strip().lower() == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)