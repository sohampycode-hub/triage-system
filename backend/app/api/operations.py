import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.triage import ws_manager
from app.core.database import get_db
from app.models.user import User
from app.security.rbac import require_roles
from app.services.operations_service import (
    assign_patient_resources,
    create_doctor,
    create_treatment_bay,
    list_doctors,
    list_treatment_bays,
    release_patient_resources,
)

router = APIRouter(prefix="/operations", tags=["Doctors & Treatment Bays"])


class DoctorCreateRequest(BaseModel):
    doctor_code: str = Field(..., min_length=2, max_length=32)
    display_name: str = Field(..., min_length=2, max_length=120)
    specialty: str = Field(..., min_length=2, max_length=100)
    is_available: bool = True


class DoctorResponse(BaseModel):
    id: uuid.UUID
    doctor_code: str
    display_name: str
    specialty: str
    is_available: bool
    updated_at: datetime


class BayCreateRequest(BaseModel):
    bay_code: str = Field(..., min_length=2, max_length=32)
    bay_type: str = Field(..., min_length=2, max_length=64)
    capacity_tier: int = Field(default=1, ge=1, le=5)
    is_operational: bool = True


class BayResponse(BaseModel):
    id: uuid.UUID
    bay_code: str
    bay_type: str
    capacity_tier: int
    is_occupied: bool
    is_operational: bool
    updated_at: datetime


class AssignResourcesRequest(BaseModel):
    patient_token: str = Field(..., min_length=3, max_length=32)
    doctor_code: str | None = Field(default=None, max_length=32)
    bay_code: str | None = Field(default=None, max_length=32)


class AssignResourcesResponse(BaseModel):
    patient_token: str
    workflow_status: str
    doctor_code: str | None
    bay_code: str | None


class ReleaseResourcesRequest(BaseModel):
    patient_token: str = Field(..., min_length=3, max_length=32)
    next_status: str = Field(default="DISCHARGED", min_length=2, max_length=32)


class ReleaseResourcesResponse(BaseModel):
    patient_token: str
    workflow_status: str
    released_doctor_code: str | None
    released_bay_code: str | None


@router.post("/doctors", response_model=DoctorResponse, status_code=status.HTTP_201_CREATED)
async def register_doctor(
    payload: DoctorCreateRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> DoctorResponse:
    try:
        doc = await create_doctor(
            db,
            actor_user_id=current_user.id,
            doctor_code=payload.doctor_code,
            display_name=payload.display_name,
            specialty=payload.specialty,
            is_available=payload.is_available,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    await ws_manager.broadcast(
        {"type": "OPERATIONS_UPDATED", "reason": "DOCTOR_REGISTERED", "doctor_code": doc.doctor_code}
    )
    return DoctorResponse.model_validate(doc, from_attributes=True)


@router.get("/doctors", response_model=list[DoctorResponse])
async def get_doctors(
    _: User = Depends(require_roles("ADMIN", "DOCTOR", "TRIAGE_NURSE", "RECEPTION")),
    db: AsyncSession = Depends(get_db),
) -> list[DoctorResponse]:
    docs = await list_doctors(db)
    return [DoctorResponse.model_validate(d, from_attributes=True) for d in docs]


@router.post("/bays", response_model=BayResponse, status_code=status.HTTP_201_CREATED)
async def register_bay(
    payload: BayCreateRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> BayResponse:
    try:
        bay = await create_treatment_bay(
            db,
            actor_user_id=current_user.id,
            bay_code=payload.bay_code,
            bay_type=payload.bay_type,
            capacity_tier=payload.capacity_tier,
            is_operational=payload.is_operational,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    await ws_manager.broadcast(
        {"type": "OPERATIONS_UPDATED", "reason": "BAY_CREATED", "bay_code": bay.bay_code}
    )
    return BayResponse.model_validate(bay, from_attributes=True)


@router.get("/bays", response_model=list[BayResponse])
async def get_bays(
    _: User = Depends(require_roles("ADMIN", "DOCTOR", "TRIAGE_NURSE", "RECEPTION")),
    db: AsyncSession = Depends(get_db),
) -> list[BayResponse]:
    bays = await list_treatment_bays(db)
    return [BayResponse.model_validate(b, from_attributes=True) for b in bays]


@router.post("/assign", response_model=AssignResourcesResponse)
async def assign_resources(
    payload: AssignResourcesRequest,
    current_user: User = Depends(require_roles("DOCTOR", "TRIAGE_NURSE", "ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> AssignResourcesResponse:
    try:
        result = await assign_patient_resources(
            db,
            actor_user_id=current_user.id,
            patient_token=payload.patient_token,
            doctor_code=payload.doctor_code,
            bay_code=payload.bay_code,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    await ws_manager.broadcast(
        {
            "type": "OPERATIONS_UPDATED",
            "reason": "RESOURCE_ASSIGNED",
            "patient_token": result["patient_token"],
        }
    )
    return AssignResourcesResponse.model_validate(result)


@router.post("/release", response_model=ReleaseResourcesResponse)
async def release_resources(
    payload: ReleaseResourcesRequest,
    current_user: User = Depends(require_roles("DOCTOR", "TRIAGE_NURSE", "ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> ReleaseResourcesResponse:
    try:
        result = await release_patient_resources(
            db,
            actor_user_id=current_user.id,
            patient_token=payload.patient_token,
            next_status=payload.next_status,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    await ws_manager.broadcast(
        {
            "type": "OPERATIONS_UPDATED",
            "reason": "RESOURCE_RELEASED",
            "patient_token": result["patient_token"],
        }
    )
    return ReleaseResourcesResponse.model_validate(result)