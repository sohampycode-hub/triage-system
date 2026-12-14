from dataclasses import dataclass, field
from typing import Any

from app.security.encryption import AbstractedPatientContext


@dataclass(frozen=True)
class TriageScoreResult:
    """Deterministic output of the 14-factor triage scorer and red-flag detector."""

    priority_score: float
    base_score: float
    aging_bonus: float
    red_flag_override: bool
    red_flag_reasons: list[str] = field(default_factory=list)
    factor_breakdown: dict[str, float] = field(default_factory=dict)


FACTOR_WEIGHTS: dict[str, float] = {
    "spo2": 0.14,
    "heart_rate": 0.09,
    "systolic_bp": 0.09,
    "diastolic_bp": 0.05,
    "respiratory_rate": 0.09,
    "temperature_c": 0.06,
    "consciousness_avpu": 0.13,
    "pain_score": 0.06,
    "chief_complaint_severity": 0.09,
    "age_vulnerability": 0.05,
    "existing_conditions": 0.06,
    "wait_time": 0.04,
    "resource_demand": 0.03,
    "external_risk_transit": 0.02,
}

HIGH_RISK_CONDITIONS = frozenset(
    {
        "cardiac",
        "heart disease",
        "coronary",
        "copd",
        "asthma",
        "diabetes",
        "renal",
        "kidney",
        "stroke",
        "immunocompromised",
        "cancer",
        "pregnancy",
        "hypertension",
    }
)


def _clamp_100(value: float) -> float:
    return round(max(0.0, min(100.0, float(value))), 2)


def _score_spo2(spo2: float) -> float:
    if spo2 >= 96.0:
        return 5.0
    if spo2 >= 93.0:
        return 35.0 + (96.0 - spo2) * 10.0
    if spo2 >= 88.0:
        return 65.0 + (93.0 - spo2) * 5.0
    return 100.0


def _score_heart_rate(hr: int) -> float:
    if 60 <= hr <= 100:
        return 5.0
    if 50 <= hr < 60:
        return 25.0 + (60 - hr) * 2.5
    if 100 < hr <= 120:
        return 20.0 + (hr - 100) * 2.0
    if 40 <= hr < 50:
        return 60.0 + (50 - hr) * 3.0
    if 120 < hr <= 150:
        return 60.0 + (hr - 120) * 1.2
    return 100.0


def _score_systolic_bp(sbp: int) -> float:
    if 100 <= sbp <= 139:
        return 5.0
    if 90 <= sbp < 100:
        return 40.0 + (100 - sbp) * 2.5
    if 139 < sbp <= 165:
        return 15.0 + (sbp - 139) * 1.2
    if 80 <= sbp < 90:
        return 75.0 + (90 - sbp) * 2.0
    if 165 < sbp <= 190:
        return 50.0 + (sbp - 165) * 1.5
    return 95.0


def _score_diastolic_bp(dbp: int) -> float:
    if 65 <= dbp <= 89:
        return 5.0
    if 55 <= dbp < 65:
        return 30.0 + (65 - dbp) * 3.0
    if 89 < dbp <= 105:
        return 15.0 + (dbp - 89) * 1.8
    if 45 <= dbp < 55:
        return 65.0 + (55 - dbp) * 2.5
    if 105 < dbp <= 120:
        return 45.0 + (dbp - 105) * 2.0
    return 90.0


def _score_respiratory_rate(rr: int) -> float:
    if 12 <= rr <= 20:
        return 5.0
    if 10 <= rr < 12:
        return 30.0 + (12 - rr) * 10.0
    if 20 < rr <= 26:
        return 25.0 + (rr - 20) * 5.0
    if 8 <= rr < 10:
        return 70.0 + (10 - rr) * 10.0
    if 26 < rr <= 36:
        return 55.0 + (rr - 26) * 3.5
    return 100.0


def _score_temperature(temp_c: float) -> float:
    if 36.1 <= temp_c <= 37.5:
        return 5.0
    if 35.5 <= temp_c < 36.1:
        return 35.0 + (36.1 - temp_c) * 30.0
    if 37.5 < temp_c <= 38.8:
        return 20.0 + (temp_c - 37.5) * 20.0
    if 34.5 <= temp_c < 35.5:
        return 65.0 + (35.5 - temp_c) * 25.0
    if 38.8 < temp_c <= 40.2:
        return 50.0 + (temp_c - 38.8) * 25.0
    return 95.0


def _score_avpu(avpu: str) -> float:
    normalized = (avpu or "A").strip().upper()
    mapping = {
        "A": 5.0,
        "V": 55.0,
        "P": 85.0,
        "U": 100.0,
    }
    return mapping.get(normalized, 35.0)


def _score_pain(pain_score: int) -> float:
    clamped = max(0, min(10, int(pain_score)))
    return _clamp_100(clamped * 10.0)


def _score_complaint_severity(severity: int) -> float:
    clamped = max(1, min(10, int(severity)))
    if clamped <= 2:
        return 5.0 * clamped
    return _clamp_100(10.0 + (clamped - 2) * (90.0 / 8.0))


def _score_age(age_years: int) -> float:
    age = max(0, int(age_years))
    if age < 2:
        return 75.0
    if age < 6:
        return 50.0
    if 6 <= age < 60:
        return 10.0
    if 60 <= age < 75:
        return 45.0
    return 75.0


def _score_conditions(conditions: list[str]) -> float:
    if not conditions:
        return 0.0
    score = min(60.0, len(conditions) * 18.0)
    for cond in conditions:
        lower = cond.lower()
        if any(keyword in lower for keyword in HIGH_RISK_CONDITIONS):
            score += 12.0
    return _clamp_100(score)


def _score_wait_time(wait_minutes: float) -> float:
    mins = max(0.0, float(wait_minutes))
    return _clamp_100(min(100.0, (mins / 120.0) * 100.0))


def _score_resource_demand(demand_level: int) -> float:
    level = max(1, min(5, int(demand_level)))
    return _clamp_100((level - 1) * 25.0)


def _score_external_and_transit(env_risk: float, eta_minutes: float) -> float:
    env_component = max(0.0, min(100.0, float(env_risk)))
    eta_val = max(0.0, float(eta_minutes))
    eta_urgency = max(0.0, min(100.0, (20.0 - eta_val) * 5.0)) if eta_val < 20.0 else 0.0
    return _clamp_100(0.65 * env_component + 0.35 * eta_urgency)


def evaluate_triage_score(ctx: AbstractedPatientContext) -> TriageScoreResult:
    """Compute the 14-factor priority score and detect immediate clinical red-flag overrides."""
    vitals: dict[str, Any] = ctx.vitals or {}

    spo2 = float(vitals.get("spo2", 98.0))
    hr = int(vitals.get("heart_rate", 78))
    sbp = int(vitals.get("systolic_bp", 120))
    dbp = int(vitals.get("diastolic_bp", 80))
    rr = int(vitals.get("respiratory_rate", 16))
    temp_c = float(vitals.get("temperature_c", 36.8))
    avpu = str(vitals.get("consciousness_avpu", "A"))
    pain = int(vitals.get("pain_score", 0))
    complaint_sev = int(vitals.get("chief_complaint_severity", 3))
    env_risk = float(vitals.get("environmental_risk_score", 0.0))
    eta_mins = float(vitals.get("transit_eta_minutes", 0.0))

    breakdown: dict[str, float] = {
        "spo2": _clamp_100(_score_spo2(spo2)),
        "heart_rate": _clamp_100(_score_heart_rate(hr)),
        "systolic_bp": _clamp_100(_score_systolic_bp(sbp)),
        "diastolic_bp": _clamp_100(_score_diastolic_bp(dbp)),
        "respiratory_rate": _clamp_100(_score_respiratory_rate(rr)),
        "temperature_c": _clamp_100(_score_temperature(temp_c)),
        "consciousness_avpu": _clamp_100(_score_avpu(avpu)),
        "pain_score": _clamp_100(_score_pain(pain)),
        "chief_complaint_severity": _clamp_100(_score_complaint_severity(complaint_sev)),
        "age_vulnerability": _clamp_100(_score_age(ctx.age_years)),
        "existing_conditions": _clamp_100(_score_conditions(ctx.existing_conditions)),
        "wait_time": _clamp_100(_score_wait_time(ctx.wait_minutes)),
        "resource_demand": _clamp_100(_score_resource_demand(ctx.resource_demand_level)),
        "external_risk_transit": _clamp_100(_score_external_and_transit(env_risk, eta_mins)),
    }

    weighted_total = sum(
        breakdown[factor] * weight for factor, weight in FACTOR_WEIGHTS.items()
    )

    aging_bonus = round(min(15.0, max(0.0, ctx.wait_minutes) * 0.15), 2)
    base_score = _clamp_100(weighted_total)

    red_flags: list[str] = []
    if spo2 < 88.0:
        red_flags.append(f"Critical hypoxemia (SpO2 {spo2}% < 88%)")
    if avpu.strip().upper() == "U":
        red_flags.append("Patient unresponsive (AVPU = U)")
    if sbp < 80:
        red_flags.append(f"Severe hypotension (SBP {sbp} mmHg < 80)")
    if rr < 8 or rr > 36:
        red_flags.append(f"Critical respiratory rate ({rr}/min)")
    if hr > 150 or hr < 40:
        red_flags.append(f"Critical heart rate ({hr} bpm)")

    red_flag_override = len(red_flags) > 0
    raw_combined = base_score + aging_bonus
    if red_flag_override:
        priority_score = _clamp_100(max(95.0, raw_combined))
    else:
        priority_score = _clamp_100(raw_combined)

    return TriageScoreResult(
        priority_score=priority_score,
        base_score=base_score,
        aging_bonus=aging_bonus,
        red_flag_override=red_flag_override,
        red_flag_reasons=red_flags,
        factor_breakdown=breakdown,
    )