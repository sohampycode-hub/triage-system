import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditEvent
from app.models.clinical import Patient
from app.models.operations import Doctor, TreatmentBay
from app.services.triage_service import runtime_state


async def create_doctor(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID,
    doctor_code: str,
    display_name: str,
    specialty: str,
    is_available: bool = True,
) -> Doctor:
    code = doctor_code.strip().upper()
    existing = await db.execute(select(Doctor).where(Doctor.doctor_code == code))
    if existing.scalar_one_or_none() is not None:
        raise ValueError(f"Doctor with code '{code}' already exists.")

    now = datetime.now(timezone.utc)
    doc = Doctor(
        doctor_code=code,
        display_name=display_name.strip(),
        specialty=specialty.strip(),
        is_available=is_available,
        updated_at=now,
    )
    db.add(doc)
    await db.flush()

    db.add(
        AuditEvent(
            actor_user_id=actor_user_id,
            action="DOCTOR_REGISTERED",
            entity_type="doctor",
            entity_id=code,
            metadata_json={"specialty": doc.specialty, "is_available": doc.is_available},
        )
    )
    await db.commit()
    await db.refresh(doc)
    return doc


async def list_doctors(db: AsyncSession) -> list[Doctor]:
    res = await db.execute(select(Doctor).order_by(Doctor.doctor_code.asc()))
    return list(res.scalars().all())


async def create_treatment_bay(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID,
    bay_code: str,
    bay_type: str,
    capacity_tier: int = 1,
    is_operational: bool = True,
) -> TreatmentBay:
    code = bay_code.strip().upper()
    existing = await db.execute(select(TreatmentBay).where(TreatmentBay.bay_code == code))
    if existing.scalar_one_or_none() is not None:
        raise ValueError(f"Treatment bay with code '{code}' already exists.")

    now = datetime.now(timezone.utc)
    bay = TreatmentBay(
        bay_code=code,
        bay_type=bay_type.strip().upper(),
        capacity_tier=max(1, int(capacity_tier)),
        is_occupied=False,
        is_operational=is_operational,
        updated_at=now,
    )
    db.add(bay)
    await db.flush()

    db.add(
        AuditEvent(
            actor_user_id=actor_user_id,
            action="BAY_CREATED",
            entity_type="treatment_bay",
            entity_id=code,
            metadata_json={
                "bay_type": bay.bay_type,
                "capacity_tier": bay.capacity_tier,
                "is_operational": bay.is_operational,
            },
        )
    )
    await db.commit()
    await db.refresh(bay)
    return bay


async def list_treatment_bays(db: AsyncSession) -> list[TreatmentBay]:
    res = await db.execute(select(TreatmentBay).order_by(TreatmentBay.bay_code.asc()))
    return list(res.scalars().all())


async def assign_patient_resources(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID,
    patient_token: str,
    doctor_code: str | None = None,
    bay_code: str | None = None,
) -> dict[str, Any]:
    async with runtime_state._lock:
        token = patient_token.strip().upper()
        patient_res = await db.execute(select(Patient).where(Patient.patient_token == token))
        patient = patient_res.scalar_one_or_none()
        if patient is None:
            raise LookupError(f"Patient '{token}' not found.")

        prev_doctor_id = patient.assigned_doctor_id
        prev_bay_id = patient.assigned_bay_id
        prev_status = patient.workflow_status

        assigned_doctor: Doctor | None = None
        assigned_bay: TreatmentBay | None = None
        now = datetime.now(timezone.utc)

        if doctor_code:
            d_code = doctor_code.strip().upper()
            d_res = await db.execute(select(Doctor).where(Doctor.doctor_code == d_code))
            assigned_doctor = d_res.scalar_one_or_none()
            if assigned_doctor is None:
                raise LookupError(f"Doctor '{d_code}' not found.")
            if not assigned_doctor.is_available and patient.assigned_doctor_id != assigned_doctor.id:
                raise ValueError(f"Doctor '{d_code}' is currently unavailable.")
            assigned_doctor.is_available = False
            assigned_doctor.updated_at = now
            patient.assigned_doctor_id = assigned_doctor.id

        if bay_code:
            b_code = bay_code.strip().upper()
            b_res = await db.execute(select(TreatmentBay).where(TreatmentBay.bay_code == b_code))
            assigned_bay = b_res.scalar_one_or_none()
            if assigned_bay is None:
                raise LookupError(f"Treatment bay '{b_code}' not found.")
            if not assigned_bay.is_operational:
                raise ValueError(f"Treatment bay '{b_code}' is out of service.")
            if assigned_bay.is_occupied and patient.assigned_bay_id != assigned_bay.id:
                raise ValueError(f"Treatment bay '{b_code}' is already occupied.")
            assigned_bay.is_occupied = True
            assigned_bay.updated_at = now
            patient.assigned_bay_id = assigned_bay.id

        patient.workflow_status = "ASSIGNED"
        patient.updated_at = now

        runtime_state.undo_stack.push(
            patient_token=token,
            action_type="RESOURCE_ASSIGNMENT",
            previous_state={
                "assigned_doctor_id": str(prev_doctor_id) if prev_doctor_id else None,
                "assigned_bay_id": str(prev_bay_id) if prev_bay_id else None,
                "workflow_status": prev_status,
                "doctor_id": str(assigned_doctor.id) if assigned_doctor else None,
                "bay_id": str(assigned_bay.id) if assigned_bay else None,
            },
            applied_state={
                "assigned_doctor_id": str(patient.assigned_doctor_id)
                if patient.assigned_doctor_id
                else None,
                "assigned_bay_id": str(patient.assigned_bay_id)
                if patient.assigned_bay_id
                else None,
                "workflow_status": patient.workflow_status,
            },
            actor_id=str(actor_user_id),
        )
        runtime_state.timeline.append(
            patient_token=token,
            action_type="RESOURCE_ASSIGNMENT",
            actor_id=str(actor_user_id),
            summary=f"Assigned {token} -> doctor={doctor_code or '-'}, bay={bay_code or '-'}",
            before_state={"workflow_status": prev_status},
            after_state={
                "workflow_status": patient.workflow_status,
                "doctor_code": assigned_doctor.doctor_code if assigned_doctor else None,
                "bay_code": assigned_bay.bay_code if assigned_bay else None,
            },
        )

        db.add(
            AuditEvent(
                actor_user_id=actor_user_id,
                patient_id=patient.id,
                action="PATIENT_RESOURCES_ASSIGNED",
                entity_type="patient",
                entity_id=token,
                metadata_json={
                    "doctor_code": assigned_doctor.doctor_code if assigned_doctor else None,
                    "bay_code": assigned_bay.bay_code if assigned_bay else None,
                    "workflow_status": patient.workflow_status,
                },
            )
        )
        await db.commit()

        return {
            "patient_token": token,
            "workflow_status": patient.workflow_status,
            "doctor_code": assigned_doctor.doctor_code if assigned_doctor else None,
            "bay_code": assigned_bay.bay_code if assigned_bay else None,
        }


async def release_patient_resources(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID,
    patient_token: str,
    next_status: str = "DISCHARGED",
) -> dict[str, Any]:
    async with runtime_state._lock:
        token = patient_token.strip().upper()
        patient_res = await db.execute(select(Patient).where(Patient.patient_token == token))
        patient = patient_res.scalar_one_or_none()
        if patient is None:
            raise LookupError(f"Patient '{token}' not found.")

        now = datetime.now(timezone.utc)
        released_doctor_code: str | None = None
        released_bay_code: str | None = None

        if patient.assigned_doctor_id is not None:
            d_res = await db.execute(select(Doctor).where(Doctor.id == patient.assigned_doctor_id))
            doc = d_res.scalar_one_or_none()
            if doc is not None:
                doc.is_available = True
                doc.updated_at = now
                released_doctor_code = doc.doctor_code
            patient.assigned_doctor_id = None

        if patient.assigned_bay_id is not None:
            b_res = await db.execute(
                select(TreatmentBay).where(TreatmentBay.id == patient.assigned_bay_id)
            )
            bay = b_res.scalar_one_or_none()
            if bay is not None:
                bay.is_occupied = False
                bay.updated_at = now
                released_bay_code = bay.bay_code
            patient.assigned_bay_id = None

        patient.workflow_status = next_status.strip().upper()
        patient.updated_at = now

        runtime_state.timeline.append(
            patient_token=token,
            action_type="RESOURCE_RELEASED",
            actor_id=str(actor_user_id),
            summary=f"Released resources for {token} -> status={patient.workflow_status}",
            after_state={
                "workflow_status": patient.workflow_status,
                "released_doctor": released_doctor_code,
                "released_bay": released_bay_code,
            },
        )
        db.add(
            AuditEvent(
                actor_user_id=actor_user_id,
                patient_id=patient.id,
                action="PATIENT_RESOURCES_RELEASED",
                entity_type="patient",
                entity_id=token,
                metadata_json={
                    "workflow_status": patient.workflow_status,
                    "released_doctor": released_doctor_code,
                    "released_bay": released_bay_code,
                },
            )
        )
        await db.commit()

        return {
            "patient_token": token,
            "workflow_status": patient.workflow_status,
            "released_doctor_code": released_doctor_code,
            "released_bay_code": released_bay_code,
        }