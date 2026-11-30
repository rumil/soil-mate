"""Care event recording, merging and editing."""

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.soil_mate.core.events import (
    CareEvent,
    EventNotFoundError,
    EventSource,
    EventType,
    delete,
    last,
    record,
    update,
)

T0 = datetime(2026, 11, 1, 12, tzinfo=UTC)


def ev(
    eid: str,
    hours: float = 0,
    kind: EventType = EventType.WATERING,
    source: EventSource = EventSource.DETECTED,
) -> CareEvent:
    return CareEvent(eid, kind, T0 + timedelta(hours=hours), source)


def test_manual_watering_merges_with_nearby_detection() -> None:
    events, merged = record(
        [ev("d1")],
        ev("m1", 2, source=EventSource.BUTTON).__class__(
            "m1",
            EventType.WATERING,
            T0 + timedelta(hours=2),
            EventSource.BUTTON,
            user_id="u1",
            note="hi",
        ),
    )
    assert len(events) == 1
    assert merged.event_id == "d1"
    assert merged.confirmed and merged.user_id == "u1" and merged.note == "hi"


def test_manual_far_from_detection_is_added_and_confirmed() -> None:
    events, added = record([ev("d1")], ev("m1", 10, source=EventSource.SERVICE))
    assert [e.event_id for e in events] == ["d1", "m1"]
    assert added.confirmed


def test_other_types_never_merge_and_ids_dedupe() -> None:
    events, _ = record([ev("d1")], ev("r1", 1, EventType.REPOTTING, EventSource.SERVICE))
    assert len(events) == 2
    events, _ = record(events, ev("r1", 3, EventType.REPOTTING, EventSource.SERVICE))
    assert len(events) == 2
    assert next(e for e in events if e.event_id == "r1").at == T0 + timedelta(hours=3)


def test_detected_event_is_added_unconfirmed() -> None:
    events, added = record([], ev("d2"))
    assert events == [added] and not added.confirmed and added.detected


def test_update_and_delete() -> None:
    events = [ev("a"), ev("b", 5)]
    events, changed = update(
        events, "a", at=T0 + timedelta(hours=9), note="moved", event_type=EventType.FERTILIZING
    )
    assert [e.event_id for e in events] == ["b", "a"]
    assert (
        changed.confirmed
        and changed.note == "moved"
        and changed.event_type is EventType.FERTILIZING
    )
    events, removed = delete(events, "b")
    assert removed.event_id == "b" and [e.event_id for e in events] == ["a"]
    with pytest.raises(EventNotFoundError):
        delete(events, "zzz")
    with pytest.raises(EventNotFoundError):
        update(events, "zzz", note="x")


def test_last_and_roundtrip() -> None:
    events = [ev("a"), ev("b", 5), ev("c", 1, EventType.FERTILIZING)]
    assert last(events, EventType.WATERING).event_id == "b"  # type: ignore[union-attr]
    assert last(events, EventType.PRUNING) is None
    original = CareEvent("x", EventType.CUSTOM, T0, EventSource.ASSIST, "u", "n", True)
    assert CareEvent.from_dict(original.as_dict()) == original
