import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dsa import (
    AgingLoopRunner,
    ClinicalTimelineLog,
    ClinicalUndoStack,
    HashIndexedMaxHeap,
    HeapEntry,
    TriageScoreResult,
    apply_aging_tick,
    evaluate_triage_score,
)
from app.models.audit import AuditEvent
from app.models.clinical import Patient, TriageScore, VitalLog
from app.models.operations import Doctor, TreatmentBay
from app.security.encryption import (
    AbstractedPatientContext,
    abstract_patient_for_dsa,
    get_encryptor,
)


@dataclass
class TriageRuntimeState:
    heap: HashIndexedMaxHeap
    contexts: dict[str, AbstractedPatientContext]
    patient_ids_by_token: dict[str, uuid.UUID]
    timeline: ClinicalTimelineLog
    undo_stack: ClinicalUndoStack
    aging_runner: AgingLoopRunner
    next_sequence: int = 1
    _lock: asyncio.Lock = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self._lock is None:
            self._lock = asyncio.Lock()


runtime_state = TriageRuntimeState(
    heap=HashIndexedMaxHeap(),
    contexts={},
    patient_ids_by_token={},
    timeline=ClinicalTimelineLog(max_events=5000),
    undo_stack=ClinicalUndoStack(max_depth=100),
    aging_runner=AgingLoopRunner(
        HashIndexedMaxHeap(),
        {},
        tick_interval_seconds=30.0,
    ),
)
runtime_state.aging_runner.heap = runtime_state.heap
runtime_state.aging_runner.contexts_by_token = runtime_state.contexts


def _build_vitals_dict(
    *,
    spo2: float,
    heart_rate: int,
    systolic_bp: int,
    diastolic_bp: int,
    respiratory_rate: int,
    temperature_c: float,
    consciousness_avpu: str,
    pain_score: int,
    chief_complaint_severity: int,
    environmental_risk_score: float = 0.0,
    transit_eta_minutes: float = 0.0,
) -> dict[str, Any]:
    return {
        "spo2": float(spo2),
        "heart_rate": int(heart_rate),
        "systolic_bp": int(systolic_bp),
        "diastolic_bp": int(diastolic_bp),
        "respiratory_rate": int(respiratory_rate),
        "temperature_c": float(temperature_c),
        "consciousness_avpu": str(consciousness_avpu).strip().upper(),
        "pain_score": int(pain_score),
        "chief_complaint_severity": int(chief_complaint_severity),
        "environmental_risk_score": float(environmental_risk_score),
        "transit_eta_minutes": float(transit_eta_minutes),
    }


async def intake_patient(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID,
    full_name: str,
    phone: str | None,
    age_years: int,
    sex: str,
    chief_complaint: str,
    chief_complaint_severity: int,
    existing_conditions: list[str],
    spo2: float,
    heart_rate: int,
    systolic_bp: int,
    diastolic_bp: int,
    respiratory_rate: int,
    temperature_c: float,
    consciousness_avpu: str,
    pain_score: int,
    resource_demand_level: int = 2,
    environmental_risk_score: float = 0.0,
    transit_eta_minutes: float = 0.0,
) -> tuple[Patient, TriageScoreResult, str]:
    async with runtime_state._lock:
        max_seq_res = await db.execute(select(func.max(Patient.arrival_sequence)))
        db_max_seq = int(max_seq_res.scalar_one_or_none() or 0)
        if runtime_state.next_sequence <= db_max_seq:
            runtime_state.next_sequence = db_max_seq + 1

        seq = runtime_state.next_sequence
        runtime_state.next_sequence += 1

        patient_token = f"TRG-{seq:05d}"
        encryptor = get_encryptor()
        now = datetime.now(timezone.utc)
        normalized_avpu = str(consciousness_avpu).strip().upper()

        vitals_dict = _build_vitals_dict(
            spo2=spo2,
            heart_rate=heart_rate,
            systolic_bp=systolic_bp,
            diastolic_bp=diastolic_bp,
            respiratory_rate=respiratory_rate,
            temperature_c=temperature_c,
            consciousness_avpu=normalized_avpu,
            pain_score=pain_score,
            chief_complaint_severity=chief_complaint_severity,
            environmental_risk_score=environmental_risk_score,
            transit_eta_minutes=transit_eta_minutes,
        )

        patient = Patient(
            patient_token=patient_token,
            arrival_sequence=seq,
            full_name_enc=encryptor.encrypt_text(full_name.strip()),
            phone_enc=encryptor.encrypt_text(phone.strip()) if phone else None,
            age_years=age_years,
            sex=sex.strip().upper(),
            existing_conditions=list(existing_conditions),
            workflow_status="WAITING",
            arrived_at=now,
            updated_at=now,
        )
        db.add(patient)
        await db.flush()

        vital_row = VitalLog(
            patient_id=patient.id,
            heart_rate=heart_rate,
            spo2=spo2,
            systolic_bp=systolic_bp,
            diastolic_bp=diastolic_bp,
            respiratory_rate=respiratory_rate,
            temperature_c=temperature_c,
            consciousness_avpu=normalized_avpu,
            pain_score=pain_score,
            chief_complaint=chief_complaint.strip(),
            chief_complaint_severity=chief_complaint_severity,
            resource_demand_level=resource_demand_level,
            environmental_risk_score=environmental_risk_score,
            transit_eta_minutes=transit_eta_minutes,
            recorded_at=now,
        )
        db.add(vital_row)

        ctx = abstract_patient_for_dsa(
            patient_token=patient_token,
            age_years=age_years,
            existing_conditions=existing_conditions,
            vitals=vitals_dict,
            wait_minutes=0.0,
            resource_demand_level=resource_demand_level,
            arrival_sequence=seq,
        )
        score_res = evaluate_triage_score(ctx)

        score_row = TriageScore(
            patient_id=patient.id,
            priority_score=score_res.priority_score,
            base_score=score_res.base_score,
            aging_bonus=score_res.aging_bonus,
            red_flag_override=score_res.red_flag_override,
            red_flag_reasons=list(score_res.red_flag_reasons),
            factor_breakdown=dict(score_res.factor_breakdown),
            calculated_at=now,
        )
        db.add(score_row)

        entry = HeapEntry(
            patient_token=patient_token,
            priority=score_res.priority_score,
            arrival_sequence=seq,
            red_flag_override=score_res.red_flag_override,
            payload={
                "age_years": age_years,
                "sex": patient.sex,
                "wait_minutes": 0.0,
                "resource_demand_level": resource_demand_level,
                "base_score": score_res.base_score,
                "aging_bonus": score_res.aging_bonus,
                "red_flag_reasons": list(score_res.red_flag_reasons),
                "workflow_status": "WAITING",
            },
        )
        runtime_state.heap.push(entry)
        runtime_state.contexts[patient_token] = ctx
        runtime_state.patient_ids_by_token[patient_token] = patient.id

        runtime_state.undo_stack.push(
            patient_token=patient_token,
            action_type="PATIENT_INTAKE",
            previous_state={"in_queue": False, "workflow_status": None},
            applied_state={
                "in_queue": True,
                "workflow_status": "WAITING",
                "priority_score": score_res.priority_score,
                "red_flag_override": score_res.red_flag_override,
            },
            actor_id=str(actor_user_id),
        )
        runtime_state.timeline.append(
            patient_token=patient_token,
            action_type="PATIENT_INTAKE",
            actor_id=str(actor_user_id),
            summary=f"Intake {patient_token} with priority {score_res.priority_score}",
            after_state={
                "priority_score": score_res.priority_score,
                "red_flag_override": score_res.red_flag_override,
            },
        )

        db.add(
            AuditEvent(
                actor_user_id=actor_user_id,
                patient_id=patient.id,
                action="PATIENT_INTAKE",
                entity_type="patient",
                entity_id=patient_token,
                metadata_json={
                    "priority_score": score_res.priority_score,
                    "red_flag_override": score_res.red_flag_override,
                },
            )
        )
        await db.commit()
        await db.refresh(patient)
        return patient, score_res, patient_token


async def record_vitals_and_reprioritize(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID,
    patient_token: str,
    spo2: float,
    heart_rate: int,
    systolic_bp: int,
    diastolic_bp: int,
    respiratory_rate: int,
    temperature_c: float,
    consciousness_avpu: str,
    pain_score: int,
    chief_complaint_severity: int | None = None,
    resource_demand_level: int | None = None,
) -> tuple[TriageScoreResult, float, float]:
    async with runtime_state._lock:
        token = patient_token.strip().upper()
        ctx = runtime_state.contexts.get(token)
        existing_entry = runtime_state.heap.get(token)
        if ctx is None or existing_entry is None:
            raise LookupError(f"Patient '{token}' is not currently in the active triage queue.")

        prev_priority = existing_entry.priority
        prev_red_flag = existing_entry.red_flag_override
        prev_vitals = dict(ctx.vitals)
        normalized_avpu = str(consciousness_avpu).strip().upper()

        updated_vitals = dict(ctx.vitals)
        updated_vitals.update(
            {
                "spo2": float(spo2),
                "heart_rate": int(heart_rate),
                "systolic_bp": int(systolic_bp),
                "diastolic_bp": int(diastolic_bp),
                "respiratory_rate": int(respiratory_rate),
                "temperature_c": float(temperature_c),
                "consciousness_avpu": normalized_avpu,
                "pain_score": int(pain_score),
            }
        )
        resolved_severity = (
            int(chief_complaint_severity)
            if chief_complaint_severity is not None
            else int(updated_vitals.get("chief_complaint_severity", 3))
        )
        updated_vitals["chief_complaint_severity"] = resolved_severity

        new_demand = (
            int(resource_demand_level)
            if resource_demand_level is not None
            else ctx.resource_demand_level
        )

        new_ctx = AbstractedPatientContext(
            patient_token=ctx.patient_token,
            age_years=ctx.age_years,
            existing_conditions=list(ctx.existing_conditions),
            vitals=updated_vitals,
            wait_minutes=ctx.wait_minutes,
            resource_demand_level=new_demand,
            arrival_sequence=ctx.arrival_sequence,
        )
        score_res = evaluate_triage_score(new_ctx)

        updated_payload = dict(existing_entry.payload)
        updated_payload.update(
            {
                "resource_demand_level": new_demand,
                "base_score": score_res.base_score,
                "aging_bonus": score_res.aging_bonus,
                "red_flag_reasons": list(score_res.red_flag_reasons),
            }
        )
        runtime_state.heap.update_priority(
            token,
            new_priority=score_res.priority_score,
            red_flag_override=score_res.red_flag_override,
            payload=updated_payload,
        )
        runtime_state.contexts[token] = new_ctx

        patient_uuid = runtime_state.patient_ids_by_token.get(token)
        if patient_uuid is not None:
            now = datetime.now(timezone.utc)
            db.add(
                VitalLog(
                    patient_id=patient_uuid,
                    heart_rate=heart_rate,
                    spo2=spo2,
                    systolic_bp=systolic_bp,
                    diastolic_bp=diastolic_bp,
                    respiratory_rate=respiratory_rate,
                    temperature_c=temperature_c,
                    consciousness_avpu=normalized_avpu,
                    pain_score=pain_score,
                    chief_complaint="Follow-up vitals assessment",
                    chief_complaint_severity=resolved_severity,
                    resource_demand_level=new_demand,
                    environmental_risk_score=float(
                        updated_vitals.get("environmental_risk_score", 0.0)
                    ),
                    transit_eta_minutes=float(
                        updated_vitals.get("transit_eta_minutes", 0.0)
                    ),
                    recorded_at=now,
                )
            )
            db.add(
                TriageScore(
                    patient_id=patient_uuid,
                    priority_score=score_res.priority_score,
                    base_score=score_res.base_score,
                    aging_bonus=score_res.aging_bonus,
                    red_flag_override=score_res.red_flag_override,
                    red_flag_reasons=list(score_res.red_flag_reasons),
                    factor_breakdown=dict(score_res.factor_breakdown),
                    calculated_at=now,
                )
            )
            db.add(
                AuditEvent(
                    actor_user_id=actor_user_id,
                    patient_id=patient_uuid,
                    action="VITALS_UPDATED",
                    entity_type="patient",
                    entity_id=token,
                    metadata_json={
                        "previous_priority": prev_priority,
                        "new_priority": score_res.priority_score,
                        "red_flag_override": score_res.red_flag_override,
                    },
                )
            )
            await db.commit()

        runtime_state.undo_stack.push(
            patient_token=token,
            action_type="VITALS_UPDATE",
            previous_state={
                "priority": prev_priority,
                "red_flag_override": prev_red_flag,
                "vitals": prev_vitals,
                "resource_demand_level": ctx.resource_demand_level,
            },
            applied_state={
                "priority": score_res.priority_score,
                "red_flag_override": score_res.red_flag_override,
                "vitals": updated_vitals,
                "resource_demand_level": new_demand,
            },
            actor_id=str(actor_user_id),
        )
        runtime_state.timeline.append(
            patient_token=token,
            action_type="VITALS_UPDATE",
            actor_id=str(actor_user_id),
            summary=f"Vitals updated for {token}: {prev_priority} -> {score_res.priority_score}",
            before_state={"priority": prev_priority, "red_flag_override": prev_red_flag},
            after_state={
                "priority": score_res.priority_score,
                "red_flag_override": score_res.red_flag_override,
            },
        )
        return score_res, prev_priority, score_res.priority_score


async def get_ordered_queue(
    db: AsyncSession,
    *,
    advance_minutes: float = 0.0,
    actor_user_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    async with runtime_state._lock:
        if advance_minutes > 0.0:
            apply_aging_tick(
                runtime_state.heap,
                runtime_state.contexts,
                elapsed_minutes=advance_minutes,
            )
            if actor_user_id is not None:
                db.add(
                    AuditEvent(
                        actor_user_id=actor_user_id,
                        action="AGING_TICK_APPLIED",
                        entity_type="triage_queue",
                        entity_id="active_heap",
                        metadata_json={"elapsed_minutes": advance_minutes},
                    )
                )
                await db.commit()

        ordered = runtime_state.heap.snapshot_ordered()
        items: list[dict[str, Any]] = []
        for rank, entry in enumerate(ordered, start=1):
            ctx = runtime_state.contexts.get(entry.patient_token)
            items.append(
                {
                    "rank": rank,
                    "patient_token": entry.patient_token,
                    "priority_score": entry.priority,
                    "red_flag_override": entry.red_flag_override,
                    "arrival_sequence": entry.arrival_sequence,
                    "age_years": ctx.age_years if ctx else entry.payload.get("age_years"),
                    "wait_minutes": (
                        ctx.wait_minutes if ctx else entry.payload.get("wait_minutes", 0.0)
                    ),
                    "resource_demand_level": (
                        ctx.resource_demand_level
                        if ctx
                        else entry.payload.get("resource_demand_level", 1)
                    ),
                    "red_flag_reasons": entry.payload.get("red_flag_reasons", []),
                }
            )
        return items


async def pop_highest_priority_patient(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID,
) -> dict[str, Any]:
    async with runtime_state._lock:
        popped = runtime_state.heap.pop()
        if popped is None:
            raise LookupError("Triage queue is currently empty.")

        token = popped.patient_token
        ctx = runtime_state.contexts.pop(token, None)
        patient_uuid = runtime_state.patient_ids_by_token.pop(token, None)

        if patient_uuid is not None:
            res = await db.execute(select(Patient).where(Patient.id == patient_uuid))
            patient_row = res.scalar_one_or_none()
            if patient_row is not None:
                patient_row.workflow_status = "IN_TREATMENT"
                patient_row.updated_at = datetime.now(timezone.utc)
            db.add(
                AuditEvent(
                    actor_user_id=actor_user_id,
                    patient_id=patient_uuid,
                    action="PATIENT_DISPATCHED_FROM_QUEUE",
                    entity_type="patient",
                    entity_id=token,
                    metadata_json={
                        "priority_score": popped.priority,
                        "red_flag_override": popped.red_flag_override,
                    },
                )
            )
            await db.commit()

        runtime_state.undo_stack.push(
            patient_token=token,
            action_type="QUEUE_POP",
            previous_state={
                "in_queue": True,
                "priority": popped.priority,
                "arrival_sequence": popped.arrival_sequence,
                "red_flag_override": popped.red_flag_override,
                "payload": dict(popped.payload),
                "context": ctx,
            },
            applied_state={"in_queue": False, "workflow_status": "IN_TREATMENT"},
            actor_id=str(actor_user_id),
        )
        runtime_state.timeline.append(
            patient_token=token,
            action_type="QUEUE_POP",
            actor_id=str(actor_user_id),
            summary=f"Dispatched {token} (priority {popped.priority}) from queue",
            before_state={"in_queue": True, "priority": popped.priority},
            after_state={"in_queue": False, "workflow_status": "IN_TREATMENT"},
        )

        return {
            "patient_token": token,
            "priority_score": popped.priority,
            "red_flag_override": popped.red_flag_override,
            "arrival_sequence": popped.arrival_sequence,
            "wait_minutes": ctx.wait_minutes if ctx else popped.payload.get("wait_minutes", 0.0),
            "red_flag_reasons": popped.payload.get("red_flag_reasons", []),
        }

async def undo_last_action(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID,
) -> dict[str, Any]:
    async with runtime_state._lock:
        entry = runtime_state.undo_stack.pop()
        if entry is None:
            raise LookupError("Undo stack is empty; no reversible action available.")

        token = entry.patient_token
        prev = entry.previous_state

        if entry.action_type == "PRIORITY_OVERRIDE" or entry.action_type == "VITALS_UPDATE":
            if token in runtime_state.heap and "priority" in prev:
                runtime_state.heap.update_priority(
                    token,
                    new_priority=float(prev["priority"]),
                    red_flag_override=bool(prev.get("red_flag_override", False)),
                )
            if token in runtime_state.contexts and "vitals" in prev:
                old_ctx = runtime_state.contexts[token]
                from app.security.encryption import AbstractedPatientContext

                runtime_state.contexts[token] = AbstractedPatientContext(
                    patient_token=old_ctx.patient_token,
                    age_years=old_ctx.age_years,
                    existing_conditions=list(old_ctx.existing_conditions),
                    vitals=dict(prev["vitals"]),
                    wait_minutes=old_ctx.wait_minutes,
                    resource_demand_level=int(
                        prev.get("resource_demand_level", old_ctx.resource_demand_level)
                    ),
                    arrival_sequence=old_ctx.arrival_sequence,
                )

        elif entry.action_type == "QUEUE_POP":
            restored_ctx = prev.get("context")
            if restored_ctx is not None:
                runtime_state.contexts[token] = restored_ctx
            heap_entry = HeapEntry(
                patient_token=token,
                priority=float(prev["priority"]),
                arrival_sequence=int(prev["arrival_sequence"]),
                red_flag_override=bool(prev.get("red_flag_override", False)),
                payload=dict(prev.get("payload", {})),
            )
            runtime_state.heap.push(heap_entry)
            res = await db.execute(select(Patient).where(Patient.patient_token == token))
            p_row = res.scalar_one_or_none()
            if p_row is not None:
                p_row.workflow_status = "WAITING"
                p_row.updated_at = datetime.now(timezone.utc)
                runtime_state.patient_ids_by_token[token] = p_row.id

        elif entry.action_type == "RESOURCE_ASSIGNMENT":
            res = await db.execute(select(Patient).where(Patient.patient_token == token))
            p_row = res.scalar_one_or_none()
            now = datetime.now(timezone.utc)
            if p_row is not None:
                p_row.workflow_status = str(prev.get("workflow_status") or "WAITING")
                p_row.assigned_doctor_id = (
                    uuid.UUID(prev["assigned_doctor_id"])
                    if prev.get("assigned_doctor_id")
                    else None
                )
                p_row.assigned_bay_id = (
                    uuid.UUID(prev["assigned_bay_id"])
                    if prev.get("assigned_bay_id")
                    else None
                )
                p_row.updated_at = now
            if prev.get("doctor_id"):
                d_res = await db.execute(
                    select(Doctor).where(Doctor.id == uuid.UUID(prev["doctor_id"]))
                )
                doc = d_res.scalar_one_or_none()
                if doc is not None:
                    doc.is_available = True
                    doc.updated_at = now
            if prev.get("bay_id"):
                b_res = await db.execute(
                    select(TreatmentBay).where(TreatmentBay.id == uuid.UUID(prev["bay_id"]))
                )
                bay = b_res.scalar_one_or_none()
                if bay is not None:
                    bay.is_occupied = False
                    bay.updated_at = now

        runtime_state.timeline.mark_undone(
            patient_token=token,
            action_type=entry.action_type,
        )
        runtime_state.timeline.append(
            patient_token=token,
            action_type="UNDO_ACTION",
            actor_id=str(actor_user_id),
            summary=f"Undid {entry.action_type} for {token}",
            before_state=entry.applied_state,
            after_state=entry.previous_state,
        )

        db.add(
            AuditEvent(
                actor_user_id=actor_user_id,
                action="TRIAGE_ACTION_UNDONE",
                entity_type="patient",
                entity_id=token,
                metadata_json={"undone_action_type": entry.action_type},
            )
        )
        await db.commit()

        return {
            "undone_action_type": entry.action_type,
            "patient_token": token,
            "restored_state": {
                k: v for k, v in prev.items() if k != "context"
            },
        }


async def rehydrate_queue_from_db(db: AsyncSession) -> int:
    """
    Reload active WAITING patients from PostgreSQL into HashIndexedMaxHeap
    on server startup so queue state survives restarts without mock data.
    """
    async with runtime_state._lock:
        runtime_state.heap = HashIndexedMaxHeap()
        runtime_state.contexts.clear()
        runtime_state.patient_ids_by_token.clear()
        runtime_state.aging_runner.heap = runtime_state.heap
        runtime_state.aging_runner.contexts_by_token = runtime_state.contexts

        max_seq_res = await db.execute(select(func.max(Patient.arrival_sequence)))
        max_seq = max_seq_res.scalar_one_or_none() or 0
        runtime_state.next_sequence = int(max_seq) + 1

        waiting_res = await db.execute(
            select(Patient)
            .where(Patient.workflow_status == "WAITING")
            .order_by(Patient.arrival_sequence.asc())
        )
        waiting_patients = list(waiting_res.scalars().all())
        now = datetime.now(timezone.utc)
        restored = 0

        for patient in waiting_patients:
            v_res = await db.execute(
                select(VitalLog)
                .where(VitalLog.patient_id == patient.id)
                .order_by(VitalLog.recorded_at.desc())
                .limit(1)
            )
            latest_vital = v_res.scalar_one_or_none()
            if latest_vital is None:
                continue

            arrived = patient.arrived_at
            if arrived.tzinfo is None:
                arrived = arrived.replace(tzinfo=timezone.utc)
            elapsed_mins = round(max(0.0, (now - arrived).total_seconds() / 60.0), 2)

            vitals_dict = _build_vitals_dict(
                spo2=latest_vital.spo2,
                heart_rate=latest_vital.heart_rate,
                systolic_bp=latest_vital.systolic_bp,
                diastolic_bp=latest_vital.diastolic_bp,
                respiratory_rate=latest_vital.respiratory_rate,
                temperature_c=latest_vital.temperature_c,
                consciousness_avpu=latest_vital.consciousness_avpu,
                pain_score=latest_vital.pain_score,
                chief_complaint_severity=latest_vital.chief_complaint_severity,
                environmental_risk_score=latest_vital.environmental_risk_score,
                transit_eta_minutes=latest_vital.transit_eta_minutes,
            )

            ctx = abstract_patient_for_dsa(
                patient_token=patient.patient_token,
                age_years=patient.age_years,
                existing_conditions=list(patient.existing_conditions or []),
                vitals=vitals_dict,
                wait_minutes=elapsed_mins,
                resource_demand_level=latest_vital.resource_demand_level,
                arrival_sequence=patient.arrival_sequence,
            )
            score_res = evaluate_triage_score(ctx)

            entry = HeapEntry(
                patient_token=patient.patient_token,
                priority=score_res.priority_score,
                arrival_sequence=patient.arrival_sequence,
                red_flag_override=score_res.red_flag_override,
                payload={
                    "age_years": patient.age_years,
                    "sex": patient.sex,
                    "wait_minutes": elapsed_mins,
                    "resource_demand_level": latest_vital.resource_demand_level,
                    "base_score": score_res.base_score,
                    "aging_bonus": score_res.aging_bonus,
                    "red_flag_reasons": list(score_res.red_flag_reasons),
                    "workflow_status": patient.workflow_status,
                },
            )
            runtime_state.heap.push(entry)
            runtime_state.contexts[patient.patient_token] = ctx
            runtime_state.patient_ids_by_token[patient.patient_token] = patient.id
            restored += 1

        return restored


async def get_triage_analytics(db: AsyncSession) -> dict[str, Any]:
    """Compute real-time queue, clinical acuity, and resource utilization metrics."""
    async with runtime_state._lock:
        ordered = runtime_state.heap.snapshot_ordered()
        queue_count = len(ordered)
        red_flag_count = sum(1 for e in ordered if e.red_flag_override)
        avg_priority = (
            round(sum(e.priority for e in ordered) / queue_count, 2) if queue_count else 0.0
        )
        wait_values = [
            runtime_state.contexts[e.patient_token].wait_minutes
            for e in ordered
            if e.patient_token in runtime_state.contexts
        ]
        avg_wait = round(sum(wait_values) / len(wait_values), 2) if wait_values else 0.0
        max_wait = round(max(wait_values), 2) if wait_values else 0.0

    status_res = await db.execute(
        select(Patient.workflow_status, func.count(Patient.id)).group_by(Patient.workflow_status)
    )
    status_counts = {str(status_name): int(cnt) for status_name, cnt in status_res.all()}

    doc_res = await db.execute(select(Doctor))
    doctors = list(doc_res.scalars().all())
    total_doctors = len(doctors)
    available_doctors = sum(1 for d in doctors if d.is_available)

    bay_res = await db.execute(select(TreatmentBay))
    bays = list(bay_res.scalars().all())
    operational_bays = [b for b in bays if b.is_operational]
    occupied_bays = sum(1 for b in operational_bays if b.is_occupied)

    return {
        "active_queue_count": queue_count,
        "red_flag_queue_count": red_flag_count,
        "average_priority_score": avg_priority,
        "average_wait_minutes": avg_wait,
        "max_wait_minutes": max_wait,
        "workflow_status_counts": status_counts,
        "doctors_total": total_doctors,
        "doctors_available": available_doctors,
        "bays_operational": len(operational_bays),
        "bays_occupied": occupied_bays,
        "aging_loop_running": runtime_state.aging_runner.is_running,
    }


async def get_patient_clinical_chart(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID,
    patient_token: str,
) -> dict[str, Any]:
    """Decrypt patient PII and return full vitals + triage score history with audit logging."""
    token = patient_token.strip().upper()
    res = await db.execute(select(Patient).where(Patient.patient_token == token))
    patient = res.scalar_one_or_none()
    if patient is None:
        raise LookupError(f"Patient '{token}' not found.")

    encryptor = get_encryptor()
    full_name = encryptor.decrypt_text(patient.full_name_enc)
    phone = encryptor.decrypt_text(patient.phone_enc) if patient.phone_enc else None

    vitals_res = await db.execute(
        select(VitalLog)
        .where(VitalLog.patient_id == patient.id)
        .order_by(VitalLog.recorded_at.desc())
    )
    vitals_rows = list(vitals_res.scalars().all())

    scores_res = await db.execute(
        select(TriageScore)
        .where(TriageScore.patient_id == patient.id)
        .order_by(TriageScore.calculated_at.desc())
    )
    score_rows = list(scores_res.scalars().all())

    db.add(
        AuditEvent(
            actor_user_id=actor_user_id,
            patient_id=patient.id,
            action="PHI_CHART_ACCESSED",
            entity_type="patient",
            entity_id=token,
            metadata_json={"vitals_count": len(vitals_rows), "scores_count": len(score_rows)},
        )
    )
    await db.commit()

    return {
        "patient_token": patient.patient_token,
        "arrival_sequence": patient.arrival_sequence,
        "full_name": full_name,
        "phone": phone,
        "age_years": patient.age_years,
        "sex": patient.sex,
        "existing_conditions": list(patient.existing_conditions or []),
        "workflow_status": patient.workflow_status,
        "arrived_at": patient.arrived_at,
        "vitals_history": [
            {
                "id": v.id,
                "spo2": v.spo2,
                "heart_rate": v.heart_rate,
                "systolic_bp": v.systolic_bp,
                "diastolic_bp": v.diastolic_bp,
                "respiratory_rate": v.respiratory_rate,
                "temperature_c": v.temperature_c,
                "consciousness_avpu": v.consciousness_avpu,
                "pain_score": v.pain_score,
                "chief_complaint": v.chief_complaint,
                "chief_complaint_severity": v.chief_complaint_severity,
                "resource_demand_level": v.resource_demand_level,
                "recorded_at": v.recorded_at,
            }
            for v in vitals_rows
        ],
        "score_history": [
            {
                "id": s.id,
                "priority_score": s.priority_score,
                "base_score": s.base_score,
                "aging_bonus": s.aging_bonus,
                "red_flag_override": s.red_flag_override,
                "red_flag_reasons": list(s.red_flag_reasons or []),
                "factor_breakdown": dict(s.factor_breakdown or {}),
                "calculated_at": s.calculated_at,
            }
            for s in score_rows
        ],
    }