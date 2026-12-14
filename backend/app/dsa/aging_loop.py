import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.dsa.max_heap import HashIndexedMaxHeap, HeapEntry
from app.dsa.triage_scorer import TriageScoreResult, evaluate_triage_score
from app.security.encryption import AbstractedPatientContext

logger = logging.getLogger(__name__)


@dataclass
class AgingTickReport:
    """Summary of a single wait-time aging pass over the active triage heap."""

    executed_at: datetime
    elapsed_minutes: float
    evaluated_count: int
    updated_tokens: list[str] = field(default_factory=list)
    score_deltas: dict[str, tuple[float, float]] = field(default_factory=dict)


def advance_context_wait_time(
    ctx: AbstractedPatientContext,
    *,
    elapsed_minutes: float,
) -> AbstractedPatientContext:
    """Return a new AbstractedPatientContext with wait_minutes incremented by elapsed_minutes."""
    delta = max(0.0, float(elapsed_minutes))
    updated_wait = round(max(0.0, float(ctx.wait_minutes)) + delta, 4)
    return AbstractedPatientContext(
        patient_token=ctx.patient_token,
        age_years=ctx.age_years,
        existing_conditions=list(ctx.existing_conditions),
        vitals=dict(ctx.vitals),
        wait_minutes=updated_wait,
        resource_demand_level=ctx.resource_demand_level,
        arrival_sequence=ctx.arrival_sequence,
    )


def apply_aging_tick(
    heap: HashIndexedMaxHeap,
    contexts_by_token: dict[str, AbstractedPatientContext],
    *,
    elapsed_minutes: float,
    now: datetime | None = None,
) -> AgingTickReport:
    """
    Advance wait time for queued patients in `contexts_by_token`, recompute 14-factor
    triage scores, and update priorities inside `HashIndexedMaxHeap` in O(log n) per patient.
    """
    tick_time = now or datetime.now(timezone.utc)
    updated_tokens: list[str] = []
    score_deltas: dict[str, tuple[float, float]] = {}
    evaluated = 0

    for token, ctx in list(contexts_by_token.items()):
        existing_entry: HeapEntry | None = heap.get(token)
        if existing_entry is None:
            continue

        evaluated += 1
        old_score = existing_entry.priority
        updated_ctx = advance_context_wait_time(ctx, elapsed_minutes=elapsed_minutes)
        contexts_by_token[token] = updated_ctx

        score_result: TriageScoreResult = evaluate_triage_score(updated_ctx)
        new_score = score_result.priority_score

        updated_payload = dict(existing_entry.payload)
        updated_payload.update(
            {
                "wait_minutes": updated_ctx.wait_minutes,
                "base_score": score_result.base_score,
                "aging_bonus": score_result.aging_bonus,
                "red_flag_reasons": score_result.red_flag_reasons,
            }
        )

        heap.update_priority(
            token,
            new_priority=new_score,
            red_flag_override=score_result.red_flag_override,
            payload=updated_payload,
        )

        if abs(new_score - old_score) > 1e-9 or score_result.red_flag_override != existing_entry.red_flag_override:
            updated_tokens.append(token)
            score_deltas[token] = (old_score, new_score)

    return AgingTickReport(
        executed_at=tick_time,
        elapsed_minutes=max(0.0, float(elapsed_minutes)),
        evaluated_count=evaluated,
        updated_tokens=updated_tokens,
        score_deltas=score_deltas,
    )


class AgingLoopRunner:
    """Async background loop driving periodic wait-time aging ticks on a triage heap."""

    def __init__(
        self,
        heap: HashIndexedMaxHeap,
        contexts_by_token: dict[str, AbstractedPatientContext],
        *,
        tick_interval_seconds: float = 30.0,
    ) -> None:
        self.heap = heap
        self.contexts_by_token = contexts_by_token
        self.tick_interval_seconds = max(1.0, float(tick_interval_seconds))
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self.last_report: AgingTickReport | None = None

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def run_once(self, elapsed_minutes: float | None = None) -> AgingTickReport:
        minutes = (
            self.tick_interval_seconds / 60.0
            if elapsed_minutes is None
            else float(elapsed_minutes)
        )
        report = apply_aging_tick(
            self.heap,
            self.contexts_by_token,
            elapsed_minutes=minutes,
        )
        self.last_report = report
        return report

    async def _worker(self) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self.tick_interval_seconds,
                )
            except asyncio.TimeoutError:
                try:
                    await self.run_once()
                except Exception:
                    logger.exception("Error during scheduled wait-time aging tick.")

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._worker(), name="triage-aging-loop")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._stop_event.set()
        try:
            await self._task
        finally:
            self._task = None