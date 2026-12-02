"""Task visibility: no duplicates, no returning after check-off, nothing else hides a task."""

from datetime import UTC, date, datetime, timedelta

from custom_components.soil_mate.core.tasks import (
    STATE_RETENTION,
    Severity,
    TaskCandidate,
    TaskState,
    TaskStatus,
    TaskType,
    complete,
    merge_groups,
    task_key,
    touch_and_prune,
    visible,
)

TODAY = date(2026, 11, 30)


def cand(
    occ: str = "e1", sev: Severity = Severity.WARNING, kind: TaskType = TaskType.CHECK_SOIL
) -> TaskCandidate:
    return TaskCandidate(task_key("p1", kind, occ), "p1", kind, TODAY, sev)


def test_duplicates_collapse_to_most_severe() -> None:
    shown = visible([cand(), cand(sev=Severity.CRITICAL), cand()], {}, TODAY)
    assert len(shown) == 1 and shown[0].severity is Severity.CRITICAL


def test_completed_task_never_returns_but_next_occurrence_does() -> None:
    states = complete({}, cand().key, datetime(2026, 11, 30, 9, tzinfo=UTC), "u1")
    assert states[cand().key].status is TaskStatus.DONE
    assert visible([cand()], states, TODAY + timedelta(days=5)) == []
    assert visible([cand("e2")], states, TODAY) == [cand("e2")]


def test_open_task_stays_visible_and_state_roundtrips() -> None:
    """A needed task stays until it is done (D-081); old snooze fields are ignored."""
    old = {
        "key": cand().key,
        "status": "open",
        "snoozed_until": "2099-01-01",
        "snoozed_severity": 3,
    }
    states = {cand().key: TaskState.from_dict(old)}
    assert visible([cand()], states, TODAY) == [cand()]
    done = complete(states, cand().key, datetime(2026, 11, 30, tzinfo=UTC), None)[cand().key]
    assert TaskState.from_dict(done.as_dict()) == done


def test_sorting() -> None:
    later = TaskCandidate(
        task_key("p2", TaskType.REPOT, "x"),
        "p2",
        TaskType.REPOT,
        TODAY + timedelta(days=1),
        Severity.CRITICAL,
    )
    # Most urgent first, even when due later (D-068); at the same severity, watering first.
    assert visible([cand(), later], {}, TODAY) == [later, cand()]
    water = TaskCandidate(
        task_key("p3", TaskType.WATER, "y"), "p3", TaskType.WATER, TODAY, cand().severity
    )
    assert visible([cand(), water], {}, TODAY) == [water, cand()]


def test_touch_and_prune() -> None:
    states = complete({}, cand().key, datetime(2026, 11, 1, tzinfo=UTC), None)
    states |= {"orphan": TaskState("orphan")}
    touched = touch_and_prune(states, [cand()], TODAY)
    assert touched[cand().key].last_seen == TODAY and "orphan" not in touched
    later = TODAY + STATE_RETENTION + timedelta(days=1)
    assert touch_and_prune(touched, [], later) == {}
    assert cand().key in touch_and_prune(touched, [], TODAY + timedelta(days=1))


def test_merge_groups_makes_one_task_per_shared_cause() -> None:
    start = datetime(2026, 11, 30, 14, tzinfo=UTC)

    def air(plant: str, limit: float, started: datetime) -> TaskCandidate:
        return TaskCandidate(
            key=f"plant:{plant}:air:x",
            plant_id=plant,
            task_type=TaskType.AIR,
            due=started.date(),
            severity=Severity.INFO,
            reasons=("air_too_dry",),
            details=(("value", 37.0), ("limit", limit)),
            group="sensor.room",
            started=started,
        )

    other = TaskCandidate("plant:b:water:1", "b", TaskType.WATER, start.date(), Severity.WARNING)
    merged = merge_groups([air("b", 40, start), air("a", 60, start.replace(hour=16)), other])
    assert len(merged) == 2
    room = next(c for c in merged if c.group)
    assert room.key == "room:air:sensor.room:air_too_dry-2026-11-30T14:00+00:00"
    assert room.plant_id == "a" and room.members == (("a", 60.0), ("b", 40.0))
    assert other in merged
