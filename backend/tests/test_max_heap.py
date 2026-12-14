from app.dsa import HashIndexedMaxHeap, HeapEntry


def test_push_peek_and_pop_descending_priority() -> None:
    heap = HashIndexedMaxHeap()
    heap.push(HeapEntry("PT-1", 42.0, arrival_sequence=1))
    heap.push(HeapEntry("PT-2", 88.5, arrival_sequence=2))
    heap.push(HeapEntry("PT-3", 63.0, arrival_sequence=3))

    assert len(heap) == 3
    assert heap.validate_invariant()
    assert heap.peek() is not None
    assert heap.peek().patient_token == "PT-2"

    assert heap.pop().patient_token == "PT-2"
    assert heap.pop().patient_token == "PT-3"
    assert heap.pop().patient_token == "PT-1"
    assert len(heap) == 0
    assert heap.peek() is None
    assert heap.pop() is None
    assert heap.validate_invariant()


def test_tie_breaking_uses_red_flag_then_arrival_sequence() -> None:
    heap = HashIndexedMaxHeap()
    heap.push(HeapEntry("PT-EARLY", 50.0, arrival_sequence=1, red_flag_override=False))
    heap.push(HeapEntry("PT-LATE", 50.0, arrival_sequence=5, red_flag_override=False))
    heap.push(HeapEntry("PT-FLAG", 50.0, arrival_sequence=9, red_flag_override=True))

    assert heap.validate_invariant()
    assert heap.pop().patient_token == "PT-FLAG"
    assert heap.pop().patient_token == "PT-EARLY"
    assert heap.pop().patient_token == "PT-LATE"


def test_update_priority_up_and_down_preserves_invariant() -> None:
    heap = HashIndexedMaxHeap()
    for idx, score in enumerate([20.0, 40.0, 60.0, 80.0, 50.0], start=1):
        heap.push(HeapEntry(f"PT-{idx}", score, arrival_sequence=idx))

    assert heap.update_priority("PT-1", new_priority=99.0)
    assert heap.peek().patient_token == "PT-1"
    assert heap.validate_invariant()

    assert heap.update_priority("PT-1", new_priority=10.0)
    assert heap.peek().patient_token == "PT-4"
    assert heap.validate_invariant()

    assert not heap.update_priority("PT-NONEXISTENT", new_priority=75.0)


def test_remove_arbitrary_entries_keeps_index_map_consistent() -> None:
    heap = HashIndexedMaxHeap()
    tokens = ["PT-A", "PT-B", "PT-C", "PT-D", "PT-E"]
    scores = [30.0, 90.0, 70.0, 50.0, 10.0]
    for seq, (tok, sc) in enumerate(zip(tokens, scores), start=1):
        heap.push(HeapEntry(tok, sc, arrival_sequence=seq))

    # Remove root ("PT-B")
    removed_root = heap.remove("PT-B")
    assert removed_root is not None and removed_root.patient_token == "PT-B"
    assert "PT-B" not in heap
    assert heap.peek().patient_token == "PT-C"
    assert heap.validate_invariant()

    # Remove middle entry ("PT-D")
    removed_mid = heap.remove("PT-D")
    assert removed_mid is not None and removed_mid.patient_token == "PT-D"
    assert len(heap) == 3
    assert heap.validate_invariant()

    # Remove non-existent token
    assert heap.remove("PT-MISSING") is None