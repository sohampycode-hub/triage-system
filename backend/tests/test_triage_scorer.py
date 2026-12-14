from app.dsa import FACTOR_WEIGHTS, evaluate_triage_score
from app.security.encryption import abstract_patient_for_dsa


def test_weights_count_and_sum() -> None:
    assert len(FACTOR_WEIGHTS) == 14
    assert abs(sum(FACTOR_WEIGHTS.values()) - 1.0) < 1e-6


def test_stable_patient_low_score_no_red_flag() -> None:
    ctx = abstract_patient_for_dsa(
        patient_token="PT-STABLE",
        age_years=26,
        existing_conditions=[],
        vitals={
            "spo2": 99.0,
            "heart_rate": 72,
            "systolic_bp": 118,
            "diastolic_bp": 76,
            "respiratory_rate": 15,
            "temperature_c": 36.7,
            "consciousness_avpu": "A",
            "pain_score": 1,
            "chief_complaint_severity": 1,
            "environmental_risk_score": 5.0,
            "transit_eta_minutes": 25.0,
        },
        wait_minutes=2.0,
        resource_demand_level=1,
        arrival_sequence=1,
    )
    assert ctx.patient_token == "PT-STABLE"
    assert not hasattr(ctx, "full_name")

    result = evaluate_triage_score(ctx)
    assert not result.red_flag_override
    assert result.red_flag_reasons == []
    assert 0.0 <= result.priority_score < 25.0
    assert len(result.factor_breakdown) == 14


def test_red_flag_override_enforces_critical_floor() -> None:
    ctx = abstract_patient_for_dsa(
        patient_token="PT-CRIT",
        age_years=68,
        existing_conditions=["Cardiac disease"],
        vitals={
            "spo2": 82.0,
            "heart_rate": 155,
            "systolic_bp": 74,
            "diastolic_bp": 45,
            "respiratory_rate": 38,
            "temperature_c": 39.6,
            "consciousness_avpu": "U",
            "pain_score": 10,
            "chief_complaint_severity": 10,
            "environmental_risk_score": 50.0,
            "transit_eta_minutes": 4.0,
        },
        wait_minutes=10.0,
        resource_demand_level=5,
        arrival_sequence=2,
    )
    result = evaluate_triage_score(ctx)
    assert result.red_flag_override
    assert result.priority_score >= 95.0
    assert len(result.red_flag_reasons) >= 4