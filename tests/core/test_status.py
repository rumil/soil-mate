"""Deterministic fallback status (M1)."""

from datetime import UTC, datetime, timedelta

from custom_components.soil_mate.core.events import CareEvent, EventSource, EventType
from custom_components.soil_mate.core.profile import Layer, Origin, default_profile, resolve
from custom_components.soil_mate.core.status import (
    LearningStage,
    PlantInputs,
    PlantStatus,
    evaluate,
)
from custom_components.soil_mate.core.tasks import TaskType

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)


def inputs(**kw: object) -> PlantInputs:
    base: dict[str, object] = {
        "plant_id": "p1",
        "now": NOW,
        "profile": default_profile(),
        "has_soil_sensor": True,
        "moisture": 35.0,
        "moisture_reported_at": NOW - timedelta(minutes=5),
    }
    return PlantInputs(**(base | kw))  # type: ignore[arg-type]


def test_ok_never_produces_water_task() -> None:
    result = evaluate(inputs())
    assert result.status is PlantStatus.OK and not result.needs_attention and result.tasks == ()
    assert result.learning is LearningStage.LEARNING


def test_low_reading_asks_to_check_soil_not_water() -> None:
    watering = CareEvent("w1", EventType.WATERING, NOW - timedelta(days=5), EventSource.DETECTED)
    result = evaluate(inputs(moisture=12.0, last_watering=watering))
    assert result.status is PlantStatus.CHECK_SOIL
    assert [t.task_type for t in result.tasks] == [TaskType.CHECK_SOIL]
    assert result.tasks[0].key == "plant:p1:check_soil:2026-11-30T12:00+00:00"
    assert result.dry_since == NOW
    assert all(t.task_type is not TaskType.WATER for t in result.tasks)


def test_fallback_depends_on_watering_style_and_manual_wins() -> None:
    moist = resolve([Layer(Origin.LIBRARY, {"watering_style": "keep_moist"})])
    assert evaluate(inputs(profile=moist, moisture=22.0)).status is PlantStatus.CHECK_SOIL
    assert evaluate(inputs(moisture=22.0)).status is PlantStatus.OK
    assert evaluate(inputs(moisture=22.0, manual_threshold=30.0)).check_soil_below == 30.0


def test_stale_or_missing_data_means_check_sensor() -> None:
    stale = evaluate(inputs(moisture_reported_at=NOW - timedelta(hours=13)))
    assert stale.status is PlantStatus.CHECK_SENSOR
    assert stale.tasks[0].task_type is TaskType.CHECK_SENSOR
    never = evaluate(inputs(moisture=None, moisture_reported_at=None))
    assert never.tasks[0].key.endswith(":never") and never.learning is LearningStage.NO_DATA


def test_no_sensor_and_archived() -> None:
    assert evaluate(inputs(has_soil_sensor=False)).status is PlantStatus.NO_SENSOR
    archived = evaluate(inputs(archived=True, moisture=1.0))
    assert (
        archived.status is PlantStatus.ARCHIVED
        and archived.tasks == ()
        and not archived.needs_attention
    )


def test_ready_after_enough_cycles() -> None:
    assert evaluate(inputs(cycles=2)).learning is LearningStage.READY


def test_dry_spell_keeps_one_occurrence_with_hysteresis() -> None:
    start = NOW - timedelta(days=1)
    still_dry = evaluate(inputs(moisture=12.0, dry_since=start))
    assert still_dry.dry_since == start and still_dry.tasks[0].key.endswith(
        start.isoformat(timespec="minutes")
    )
    # Just above the level (within the 5 pp margin) the spell continues; no task is shown.
    near = evaluate(inputs(moisture=22.0, dry_since=start))
    assert near.status is PlantStatus.OK and near.dry_since == start
    wet = evaluate(inputs(moisture=26.0, dry_since=start))
    assert wet.dry_since is None
    stale = evaluate(inputs(moisture=None, moisture_reported_at=None, dry_since=start))
    assert stale.dry_since == start


MOIST = resolve([Layer(Origin.LIBRARY, {"watering_style": "keep_moist"})])


def _run(readings: list[tuple[int, float]], **kw: object) -> list[PlantStatus]:
    """Feed (minutes from NOW, moisture) readings, carrying the persisted spell starts."""
    dry = floor = None
    statuses = []
    for minutes, moisture in readings:
        at = NOW + timedelta(minutes=minutes)
        result = evaluate(
            inputs(
                now=at,
                moisture_reported_at=at,
                moisture=moisture,
                dry_since=dry,
                below_floor_since=floor,
                **kw,
            )
        )
        dry, floor = result.dry_since, result.below_floor_since
        statuses.append(result.status)
    return statuses


def test_safety_floor_says_water_now_while_learning() -> None:
    """Owner feedback: 14 % for a moisture-loving species is dry, whatever the calibration."""
    first = evaluate(inputs(profile=MOIST, moisture=14.0))
    assert first.status is PlantStatus.CHECK_SOIL and first.below_floor_since == NOW
    assert first.water_now_below == 15.0
    later = evaluate(
        inputs(
            profile=MOIST,
            moisture=14.0,
            now=NOW + timedelta(hours=1),
            moisture_reported_at=NOW + timedelta(hours=1),
            dry_since=first.dry_since,
            below_floor_since=first.below_floor_since,
        )
    )
    assert later.status is PlantStatus.WATER_NOW and later.learning is LearningStage.LEARNING
    assert later.reasons == ("below_safety_floor",)
    (task,) = later.tasks
    assert task.task_type is TaskType.WATER and task.severity == 3
    # Same dry spell as the check-soil task, so a checked-off "water" does not come back.
    assert task.key == "plant:p1:water:2026-11-30T12:00+00:00"


def test_single_dropout_never_says_water() -> None:
    statuses = _run([(0, 20.0), (1, 3.0), (2, 20.0), (60, 20.0), (120, 20.0)], profile=MOIST)
    assert PlantStatus.WATER_NOW not in statuses


def test_floor_latches_until_clearly_above_it() -> None:
    statuses = _run(
        [(0, 14.0), (60, 14.0), (61, 15.0), (62, 14.0), (63, 17.0), (64, 18.0)], profile=MOIST
    )
    assert statuses == [
        PlantStatus.CHECK_SOIL,
        PlantStatus.WATER_NOW,
        PlantStatus.WATER_NOW,  # 15 % is not enough to end it (integer steps flap)
        PlantStatus.WATER_NOW,
        PlantStatus.WATER_NOW,
        PlantStatus.CHECK_SOIL,  # 18 % = floor + 3: back to the cautious level
    ]


def test_floor_per_style_and_override() -> None:
    assert _run([(0, 11.0), (60, 11.0)]) == [PlantStatus.CHECK_SOIL] * 2  # top_dry floor is 10 %
    assert _run([(0, 9.0), (60, 9.0)])[-1] is PlantStatus.WATER_NOW
    assert _run([(0, 11.0), (60, 11.0)], safety_floor=12.0)[-1] is PlantStatus.WATER_NOW
    # The check level is never below the floor, so a low manual threshold cannot hide it.
    result = evaluate(inputs(moisture=11.0, manual_threshold=8.0, safety_floor=12.0))
    assert result.check_soil_below == 12.0 and result.status is PlantStatus.CHECK_SOIL


def test_never_water_above_floor() -> None:
    for moisture in range(10, 60):
        statuses = _run([(m, float(moisture)) for m in (0, 60, 600)], profile=MOIST)
        assert (PlantStatus.WATER_NOW in statuses) == (moisture < 15)
