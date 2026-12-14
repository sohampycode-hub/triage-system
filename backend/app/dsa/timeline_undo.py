from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4


@dataclass(frozen=True)
class TimelineEvent:
    """Immutable chronological record of a triage or clinical workflow action."""

    event_id: UUID
    timestamp: datetime
    patient_token: str
    action_type: str
    actor_id: str | None = None
    summary: str = ""
    before_state: dict[str, Any] = field(default_factory=dict)
    after_state: dict[str, Any] = field(default_factory=dict)
    undone: bool = False


@dataclass(frozen=True)
class UndoEntry:
    """Snapshot stored on the LIFO stack to revert a reversible action."""

    undo_id: UUID
    created_at: datetime
    patient_token: str
    action_type: str
    actor_id: str | None
    previous_state: dict[str, Any]
    applied_state: dict[str, Any]


class ClinicalTimelineLog:
    """Chronological log of clinical and triage queue actions."""

    def __init__(self, max_events: int = 2000) -> None:
        self._events: deque[TimelineEvent] = deque(maxlen=max(1, int(max_events)))

    def __len__(self) -> int:
        return len(self._events)

    def append(
        self,
        *,
        patient_token: str,
        action_type: str,
        actor_id: str | None = None,
        summary: str = "",
        before_state: dict[str, Any] | None = None,
        after_state: dict[str, Any] | None = None,
    ) -> TimelineEvent:
        event = TimelineEvent(
            event_id=uuid4(),
            timestamp=datetime.now(timezone.utc),
            patient_token=patient_token,
            action_type=action_type,
            actor_id=actor_id,
            summary=summary,
            before_state=dict(before_state or {}),
            after_state=dict(after_state or {}),
            undone=False,
        )
        self._events.append(event)
        return event

    def mark_undone(self, *, patient_token: str, action_type: str) -> bool:
        """Mark the most recent matching non-undone event as undone."""
        for idx in range(len(self._events) - 1, -1, -1):
            ev = self._events[idx]
            if not ev.undone and ev.patient_token == patient_token and ev.action_type == action_type:
                self._events[idx] = TimelineEvent(
                    event_id=ev.event_id,
                    timestamp=ev.timestamp,
                    patient_token=ev.patient_token,
                    action_type=ev.action_type,
                    actor_id=ev.actor_id,
                    summary=ev.summary,
                    before_state=ev.before_state,
                    after_state=ev.after_state,
                    undone=True,
                )
                return True
        return False

    def list_events(
        self,
        *,
        patient_token: str | None = None,
        limit: int = 100,
    ) -> list[TimelineEvent]:
        items = list(self._events)
        if patient_token:
            items = [e for e in items if e.patient_token == patient_token]
        if limit > 0:
            items = items[-limit:]
        return items


class ClinicalUndoStack:
    """Bounded LIFO undo stack for reverting recent reversible triage actions."""

    def __init__(self, max_depth: int = 50) -> None:
        self._stack: deque[UndoEntry] = deque(maxlen=max(1, int(max_depth)))

    def __len__(self) -> int:
        return len(self._stack)

    def is_empty(self) -> bool:
        return len(self._stack) == 0

    def push(
        self,
        *,
        patient_token: str,
        action_type: str,
        previous_state: dict[str, Any],
        applied_state: dict[str, Any] | None = None,
        actor_id: str | None = None,
    ) -> UndoEntry:
        entry = UndoEntry(
            undo_id=uuid4(),
            created_at=datetime.now(timezone.utc),
            patient_token=patient_token,
            action_type=action_type,
            actor_id=actor_id,
            previous_state=dict(previous_state),
            applied_state=dict(applied_state or {}),
        )
        self._stack.append(entry)
        return entry

    def pop(self) -> UndoEntry | None:
        if not self._stack:
            return None
        return self._stack.pop()

    def peek(self) -> UndoEntry | None:
        if not self._stack:
            return None
        return self._stack[-1]

    def clear(self) -> None:
        self._stack.clear()