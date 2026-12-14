import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_token: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    arrival_sequence: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)

    # Encrypted PII fields
    full_name_enc: Mapped[str] = mapped_column(Text, nullable=False)
    phone_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    national_id_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    address_enc: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Clinical & health summary fields
    age_years: Mapped[int] = mapped_column(Integer, nullable=False)
    sex: Mapped[str] = mapped_column(String(24), nullable=False)
    existing_conditions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    workflow_status: Mapped[str] = mapped_column(String(32), default="REGISTERED", nullable=False, index=True)

    assigned_doctor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True
    )
    assigned_bay_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("treatment_bays.id", ondelete="SET NULL"), nullable=True
    )

    arrived_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    vitals_logs: Mapped[list["VitalLog"]] = relationship(
        back_populates="patient", cascade="all, delete-orphan", order_by="VitalLog.recorded_at.desc()"
    )
    triage_scores: Mapped[list["TriageScore"]] = relationship(
        back_populates="patient", cascade="all, delete-orphan", order_by="TriageScore.calculated_at.desc()"
    )


class VitalLog(Base):
    __tablename__ = "vitals_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True
    )

    heart_rate: Mapped[int] = mapped_column(Integer, nullable=False)
    spo2: Mapped[float] = mapped_column(Float, nullable=False)
    systolic_bp: Mapped[int] = mapped_column(Integer, nullable=False)
    diastolic_bp: Mapped[int] = mapped_column(Integer, nullable=False)
    respiratory_rate: Mapped[int] = mapped_column(Integer, nullable=False)
    temperature_c: Mapped[float] = mapped_column(Float, nullable=False)
    consciousness_avpu: Mapped[str] = mapped_column(String(16), nullable=False)
    pain_score: Mapped[int] = mapped_column(Integer, nullable=False)
    chief_complaint: Mapped[str] = mapped_column(String(200), nullable=False)
    chief_complaint_severity: Mapped[int] = mapped_column(Integer, nullable=False)
    resource_demand_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    environmental_risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    transit_eta_minutes: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    clinical_notes_enc: Mapped[str | None] = mapped_column(Text, nullable=True)

    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    patient: Mapped["Patient"] = relationship(back_populates="vitals_logs")


class TriageScore(Base):
    __tablename__ = "triage_scores"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True
    )

    priority_score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    base_score: Mapped[float] = mapped_column(Float, nullable=False)
    aging_bonus: Mapped[float] = mapped_column(Float, nullable=False)
    red_flag_override: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    red_flag_reasons: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    factor_breakdown: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    patient: Mapped["Patient"] = relationship(back_populates="triage_scores")