import asyncio

from app.dsa import (
    AgingLoopRunner,
    HashIndexedMaxHeap,
    HeapEntry,
    advance_context_wait_time,
    apply_aging_tick,
    evaluate_triage_score,
)
from app.security.encryption import abstract_patient_for_dsa


def test_advance_context_wait_time_is_non_negative() -> None:
    ctx = abstract_patient_for_dsa(
        patient_token="PT-W1",
        age_years=40,
        existing_conditions=[],
        vitals={"spo2": 97.0},
        wait_minutes=10.0,
        resource_demand_level=2,
        arrival_sequence=1,
    )
    advanced = advance_context_wait_time(ctx, elapsed_minutes=15.0)
    assert advanced.wait_minutes == 25.0
    assert ctx.wait_minutes == 10.0

    clamped = advance_context_wait_time(ctx, elapsed_minutes=-20.0)
    assert clamped.wait_minutes == 10.0


def test_apply_aging_tick_updates_heap_scores_and_order() -> None:
    heap = HashIndexedMaxHeap()
    ctx_1 = abstract_patient_for_dsa(
        patient_token="PT-A1",
        age_years=35,
        existing_conditions=[],
        vitals={
            "spo2": 97.0,
            "heart_rate": 84,
            "systolic_bp": 124,
            "diastolic_bp": 80,
            "respiratory_rate": 16,
            "temperature_c": 37.0,
            "consciousness_avpu": "A",
            "pain_score": 4,
            "chief_complaint_severity": 4,
            "environmental_risk_score": 15.0,
            "transit_eta_minutes": 25.0,
        },
        wait_minutes=5.0,
        resource_demand_level=2,
        arrival_sequence=1,
    )
    ctx_2 = abstract_patient_for_dsa(
        patient_token="PT-A2",
        age_years=35,
        existing_conditions=[],
        vitals={
            "spo2": 97.0,
            "heart_rate": 84,
            "systolic_bp": 124,
            "diastolic_bp": 80,
            "respiratory_rate": 16,
            "temperature_c": 37.0,
            "consciousness_avpu": "A",
            "pain_score": 4,
            "chief_complaint_severity": 4,
            "environmental_risk_score": 15.0,
            "transit_eta_minutes": 25.0,
        },
        wait_minutes=2.0,
        resource_demand_level=2,
        arrival_sequence=2,
    )

    contexts = {"PT-A1": ctx_1, "PT-A2": ctx_2}
    heap.push(HeapEntry("PT-A1", evaluate_triage_score(ctx_1).priority_score, 1))
    heap.push(HeapEntry("PT-A2", evaluate_triage_score(ctx_2).priority_score, 2))

    report = apply_aging_tick(heap, contexts, elapsed_minutes=45.0)
    assert report.evaluated_count == 2
    assert set(report.updated_tokens) == {"PT-A1", "PT-A2"}
    assert contexts["PT-A1"].wait_minutes == 50.0
    assert contexts["PT-A2"].wait_minutes == 47.0
    assert heap.validate_invariant()


def test_aging_loop_runner_lifecycle() -> None:
    async def _exercise() -> None:
        heap = HashIndexedMaxHeap()
        ctx = abstract_patient_for_dsa(
            patient_token="PT-L1",
            age_years=30,
            existing_conditions=[],
            vitals={"spo2": 98.0},
            wait_minutes=0.0,
            resource_demand_level=1,
            arrival_sequence=1,
        )
        contexts = {"PT-L1": ctx}
        heap.push(HeapEntry("PT-L1", evaluate_triage_score(ctx).priority_score, 1))

        runner = AgingLoopRunner(heap, contexts, tick_interval_seconds=1.0)
        runner.start()
        assert runner.is_running
        rep = await runner.run_once(elapsed_minutes=10.0)
        assert rep.evaluated_count == 1
        assert contexts["PT-L1"].wait_minutes == 10.0
        await runner.stop()
        assert not runner.is_running

    asyncio.run(_exercise())