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
