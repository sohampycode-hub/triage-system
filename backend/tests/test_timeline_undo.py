from app.dsa import ClinicalTimelineLog, ClinicalUndoStack, HashIndexedMaxHeap, HeapEntry


def test_timeline_log_filtering_and_undone_marking() -> None:
    log = ClinicalTimelineLog(max_events=100)
    log.append(patient_token="PT-1", action_type="VITALS_LOGGED", summary="SpO2 96%")
    log.append(patient_token="PT-2", action_type="PRIORITY_OVERRIDE", summary="Score boosted")
    log.append(patient_token="PT-1", action_type="BAY_ASSIGNED", summary="Bay B1")

    assert len(log) == 3
    pt1_events = log.list_events(patient_token="PT-1")
    assert len(pt1_events) == 2

    assert log.mark_undone(patient_token="PT-1", action_type="BAY_ASSIGNED")
    assert log.list_events(patient_token="PT-1")[1].undone is True
    assert not log.mark_undone(patient_token="PT-1", action_type="NON_EXISTENT")


def test_undo_stack_lifo_bounded_and_heap_reversion() -> None:
    stack = ClinicalUndoStack(max_depth=2)
    assert stack.is_empty()

    stack.push(patient_token="PT-1", action_type="A1", previous_state={"v": 1})
    stack.push(patient_token="PT-2", action_type="A2", previous_state={"v": 2})
    stack.push(patient_token="PT-3", action_type="A3", previous_state={"v": 3})

    # max_depth=2 evicts oldest ("PT-1")
    assert len(stack) == 2
    assert stack.peek() is not None and stack.peek().patient_token == "PT-3"

    heap = HashIndexedMaxHeap()
    heap.push(HeapEntry("PT-3", 92.0, arrival_sequence=1, red_flag_override=True))
    stack.clear()
    stack.push(
        patient_token="PT-3",
        action_type="PRIORITY_OVERRIDE",
        previous_state={"priority": 48.0, "red_flag_override": False},
        applied_state={"priority": 92.0, "red_flag_override": True},
    )

    reverted = stack.pop()
    assert reverted is not None
    heap.update_priority(
        reverted.patient_token,
        new_priority=reverted.previous_state["priority"],
        red_flag_override=reverted.previous_state["red_flag_override"],
    )
    assert heap.peek().priority == 48.0
    assert not heap.peek().red_flag_override
    assert stack.is_empty()