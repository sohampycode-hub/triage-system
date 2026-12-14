from dataclasses import dataclass, field
from typing import Any


@dataclass
class HeapEntry:
    """Single item stored inside the binary max-heap."""

    patient_token: str
    priority: float
    arrival_sequence: int
    red_flag_override: bool = False
    payload: dict[str, Any] = field(default_factory=dict)


class HashIndexedMaxHeap:
    """
    Binary Max-Heap augmented with a hash map (_index_map: patient_token -> heap_index)
    for O(1) membership lookup and O(log n) in-place priority updates and removals.
    """

    def __init__(self) -> None:
        self._heap: list[HeapEntry] = []
        self._index_map: dict[str, int] = {}

    def __len__(self) -> int:
        return len(self._heap)

    def __contains__(self, patient_token: str) -> bool:
        return patient_token in self._index_map

    def _higher_priority(self, a: HeapEntry, b: HeapEntry) -> bool:
        """Return True if entry `a` belongs strictly above entry `b` in a max-heap."""
        if a.priority != b.priority:
            return a.priority > b.priority
        if a.red_flag_override != b.red_flag_override:
            return a.red_flag_override and not b.red_flag_override
        return a.arrival_sequence < b.arrival_sequence

    def _swap(self, i: int, j: int) -> None:
        if i == j:
            return
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]
        self._index_map[self._heap[i].patient_token] = i
        self._index_map[self._heap[j].patient_token] = j

    def _sift_up(self, idx: int) -> None:
        while idx > 0:
            parent_idx = (idx - 1) // 2
            if self._higher_priority(self._heap[idx], self._heap[parent_idx]):
                self._swap(idx, parent_idx)
                idx = parent_idx
            else:
                break

    def _sift_down(self, idx: int) -> None:
        size = len(self._heap)
        while True:
            left = 2 * idx + 1
            right = 2 * idx + 2
            largest = idx

            if left < size and self._higher_priority(self._heap[left], self._heap[largest]):
                largest = left
            if right < size and self._higher_priority(self._heap[right], self._heap[largest]):
                largest = right

            if largest != idx:
                self._swap(idx, largest)
                idx = largest
            else:
                break

    def _restore_heap_property(self, idx: int) -> None:
        if idx < 0 or idx >= len(self._heap):
            return
        parent_idx = (idx - 1) // 2
        if idx > 0 and self._higher_priority(self._heap[idx], self._heap[parent_idx]):
            self._sift_up(idx)
        else:
            self._sift_down(idx)

    def push(self, entry: HeapEntry) -> None:
        """Insert a new patient entry or update in place if patient_token already exists."""
        token = entry.patient_token
        if token in self._index_map:
            self.update_priority(
                token,
                new_priority=entry.priority,
                red_flag_override=entry.red_flag_override,
                payload=entry.payload,
            )
            return

        idx = len(self._heap)
        self._heap.append(entry)
        self._index_map[token] = idx
        self._sift_up(idx)

    def peek(self) -> HeapEntry | None:
        """Return the highest-priority entry without removing it."""
        if not self._heap:
            return None
        return self._heap[0]

    def pop(self) -> HeapEntry | None:
        """Remove and return the highest-priority entry in O(log n) time."""
        if not self._heap:
            return None

        top_entry = self._heap[0]
        last_idx = len(self._heap) - 1

        if last_idx == 0:
            self._heap.pop()
            del self._index_map[top_entry.patient_token]
            return top_entry

        self._swap(0, last_idx)
        self._heap.pop()
        del self._index_map[top_entry.patient_token]
        self._sift_down(0)
        return top_entry

    def update_priority(
        self,
        patient_token: str,
        *,
        new_priority: float,
        red_flag_override: bool | None = None,
        payload: dict[str, Any] | None = None,
    ) -> bool:
        """Update an existing patient's priority/flags in O(log n) time."""
        idx = self._index_map.get(patient_token)
        if idx is None:
            return False

        entry = self._heap[idx]
        entry.priority = float(new_priority)
        if red_flag_override is not None:
            entry.red_flag_override = bool(red_flag_override)
        if payload is not None:
            entry.payload = payload

        self._restore_heap_property(idx)
        return True

    def remove(self, patient_token: str) -> HeapEntry | None:
        """Remove an arbitrary patient by token in O(log n) time."""
        idx = self._index_map.get(patient_token)
        if idx is None:
            return None

        last_idx = len(self._heap) - 1
        if idx == last_idx:
            removed = self._heap.pop()
            del self._index_map[patient_token]
            return removed

        self._swap(idx, last_idx)
        removed = self._heap.pop()
        del self._index_map[patient_token]

        if idx < len(self._heap):
            self._restore_heap_property(idx)

        return removed

    def get(self, patient_token: str) -> HeapEntry | None:
        """O(1) lookup of an entry by patient_token without removing it."""
        idx = self._index_map.get(patient_token)
        if idx is None:
            return None
        return self._heap[idx]

    def snapshot_ordered(self) -> list[HeapEntry]:
        """Return entries sorted in priority order without mutating the internal heap."""
        ordered = sorted(
            self._heap,
            key=lambda e: (
                -e.priority,
                0 if e.red_flag_override else 1,
                e.arrival_sequence,
            ),
        )
        return ordered

    def validate_invariant(self) -> bool:
        """Verify max-heap property and _index_map consistency (useful in tests)."""
        if len(self._index_map) != len(self._heap):
            return False
        for i, entry in enumerate(self._heap):
            if self._index_map.get(entry.patient_token) != i:
                return False
            left = 2 * i + 1
            right = 2 * i + 2
            if left < len(self._heap) and self._higher_priority(self._heap[left], entry):
                return False
            if right < len(self._heap) and self._higher_priority(self._heap[right], entry):
                return False
        return True