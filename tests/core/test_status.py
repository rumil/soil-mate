"""Deterministic fallback status (M1)."""

from datetime import UTC, date, datetime, timedelta, timezone

from custom_components.soil_mate.core.air import AirProblem, AirResult
from custom_components.soil_mate.core.events import CareEvent, EventSource, EventType
from custom_components.soil_mate.core.forecast import Confidence, Forecast
from custom_components.soil_mate.core.profile import Layer, Origin, default_profile, resolve
from custom_components.soil_mate.core.status import (
    LearningStage,
    PlantInputs,
    PlantStatus,
    ThresholdKind,
    add_care,
    evaluate,
)
from custom_components.soil_mate.core.tasks import Severity, TaskCandidate, TaskType, merge_groups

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


def _forecast(hours: float) -> Forecast:
    due = NOW + timedelta(hours=hours)
    return Forecast(due, due, due, Confidence.MEDIUM, "profile+fit", 2.0)


def test_calibrated_pot_says_water_below_learned_threshold() -> None:
    cycle = NOW - timedelta(days=6)
    base = {"learned_threshold": 22.0, "cycle_start": cycle, "cycles": 3}
    result = evaluate(inputs(moisture=21.0, **base))
    assert result.status is PlantStatus.WATER_NOW and result.reasons == ("below_threshold",)
    assert result.threshold_kind is ThresholdKind.LEARNED and result.check_soil_below == 22.0
    (task,) = result.tasks
    assert task.task_type is TaskType.WATER and task.severity == 2
    assert task.key == "plant:p1:water:cycle-2026-11-24T12:00+00:00"
    # Clearly above the threshold: no watering task, even with a forecast far away.
    assert evaluate(inputs(moisture=35.0, forecast=_forecast(72), **base)).tasks == ()


def test_water_soon_is_a_status_without_task() -> None:
    base = {"learned_threshold": 22.0, "cycle_start": NOW - timedelta(days=5), "cycles": 3}
    soon = evaluate(inputs(moisture=24.0, forecast=_forecast(10), **base))
    assert soon.status is PlantStatus.WATER_SOON and soon.tasks == ()
    assert soon.forecast is not None
    later = evaluate(inputs(moisture=30.0, forecast=_forecast(48), **base))
    assert later.status is PlantStatus.OK
    # A forecast never drives the status before calibration.
    learning = evaluate(inputs(moisture=30.0, forecast=_forecast(10)))
    assert learning.status is PlantStatus.OK


def test_low_right_after_watering_asks_to_check() -> None:
    base = {"learned_threshold": 22.0, "cycle_start": NOW - timedelta(hours=3), "cycles": 3}
    result = evaluate(inputs(moisture=18.0, **base))
    assert result.status is PlantStatus.CHECK_SOIL and result.reasons == ("low_after_watering",)
    # ...unless below the safety floor for an hour: that is always "water now".
    floor = evaluate(
        inputs(moisture=8.0, below_floor_since=NOW - timedelta(hours=2), dry_since=NOW, **base)
    )
    assert floor.status is PlantStatus.WATER_NOW and floor.tasks[0].severity == 3


def test_manual_threshold_wins_over_learned() -> None:
    result = evaluate(
        inputs(
            moisture=26.0,
            manual_threshold=28.0,
            learned_threshold=22.0,
            cycle_start=NOW - timedelta(days=4),
        )
    )
    assert result.threshold_kind is ThresholdKind.MANUAL and result.status is PlantStatus.WATER_NOW
    learning = evaluate(inputs(moisture=26.0, manual_threshold=28.0))
    assert learning.threshold_kind is ThresholdKind.MANUAL
    assert learning.status is PlantStatus.CHECK_SOIL


def test_missing_value_waits_before_reporting_the_sensor() -> None:
    """Right after a restart the sensor has no value yet: not a sensor problem (brief 6.8)."""
    base = {"moisture": None, "moisture_reported_at": None}
    waiting = evaluate(inputs(missing_since=NOW - timedelta(minutes=1), cycles=3, **base))
    assert waiting.status is PlantStatus.OK and waiting.reasons == ("waiting_for_data",)
    assert waiting.tasks == () and waiting.learning is LearningStage.READY
    late = evaluate(inputs(missing_since=NOW - timedelta(hours=13), **base))
    assert late.status is PlantStatus.CHECK_SENSOR and late.learning is LearningStage.NO_DATA


def test_add_care_merges_air_and_routines_by_priority() -> None:
    limits = {"humidity_min": 60.0, "temperature_min": 18.0, "temperature_max": 30.0}
    dry = AirResult(humidity_7d=37.0, humidity_24h=36.0, problems=(AirProblem.TOO_DRY,))
    feed = TaskCandidate(
        "plant:p1:fertilize:x", "p1", TaskType.FERTILIZE, NOW.date(), Severity.INFO
    )
    ok = evaluate(inputs())
    combined, since = add_care(
        ok, plant_id="p1", now=NOW, air=dry, air_since={}, routine_tasks=[feed], **limits
    )
    assert combined.status is PlantStatus.AIR_TOO_DRY
    assert combined.reasons == ("air_too_dry", "fertilize_due")
    air_task = next(t for t in combined.tasks if t.task_type is TaskType.AIR)
    assert air_task.details == (("value", 37.0), ("limit", 60.0))
    assert air_task.key == "plant:p1:air:air_too_dry-2026-11-30T12:00+00:00"
    assert since == {"air_too_dry": NOW}
    # Next day the episode continues: same key, so a checked-off task stays hidden.
    later, _ = add_care(
        ok,
        plant_id="p1",
        now=NOW + timedelta(days=1),
        air=dry,
        air_since=since,
        routine_tasks=[],
        **limits,
    )
    assert next(t for t in later.tasks if t.task_type is TaskType.AIR).key == air_task.key
    # Watering needs outrank air; the air problem stays in the reasons.
    thirsty = evaluate(
        inputs(moisture=5.0, below_floor_since=NOW - timedelta(hours=2), dry_since=NOW)
    )
    urgent, _ = add_care(
        thirsty, plant_id="p1", now=NOW, air=dry, air_since={}, routine_tasks=[feed], **limits
    )
    assert urgent.status is PlantStatus.WATER_NOW and "air_too_dry" in urgent.reasons
    # Air fine again: the episode ends.
    fine, ended = add_care(
        ok,
        plant_id="p1",
        now=NOW,
        air=AirResult(humidity_7d=65.0),
        air_since=since,
        routine_tasks=[],
        **limits,
    )
    assert fine.status is PlantStatus.OK and ended == {}
    cold = AirResult(temperature_low_24h=12.0, problems=(AirProblem.TOO_COLD, AirProblem.TOO_HOT))
    both, _ = add_care(
        ok, plant_id="p1", now=NOW, air=cold, air_since={}, routine_tasks=[], **limits
    )
    assert both.status is PlantStatus.TOO_COLD
    archived = evaluate(inputs(archived=True))
    assert (
        add_care(
            archived, plant_id="p1", now=NOW, air=dry, air_since={}, routine_tasks=[feed], **limits
        )[0]
        is archived
    )


def test_silent_sensor_keeps_the_plant_on_the_radar() -> None:
    silent = {"moisture": None, "moisture_reported_at": NOW - timedelta(hours=30)}
    dry = evaluate(inputs(estimated_moisture=12.0, **silent))
    assert dry.status is PlantStatus.CHECK_SENSOR
    assert dry.reasons == ("no_recent_data", "estimated_dry")
    assert {t.task_type for t in dry.tasks} == {TaskType.CHECK_SENSOR, TaskType.CHECK_SOIL}
    assert all(t.task_type is not TaskType.WATER for t in dry.tasks)
    wet = evaluate(inputs(estimated_moisture=35.0, **silent))
    assert [t.task_type for t in wet.tasks] == [TaskType.CHECK_SENSOR]


def test_overdue_task_keeps_the_day_it_appeared() -> None:
    """A need that started two days ago is due two days ago, not "today" on every refresh."""
    start = NOW - timedelta(days=2)
    calibrated = {"learned_threshold": 20.0, "cycles": 3, "cycle_start": NOW - timedelta(days=9)}
    water = evaluate(inputs(moisture=15.0, dry_since=start, **calibrated))
    assert water.status is PlantStatus.WATER_NOW
    assert water.tasks[0].due == start.date() and water.tasks[0].started == start
    check = evaluate(inputs(moisture=12.0, dry_since=start))
    assert check.tasks[0].due == start.date() and check.tasks[0].started == start
    stale = evaluate(inputs(moisture_reported_at=NOW - timedelta(hours=40)))
    assert stale.tasks[0].due == (NOW - timedelta(hours=28)).date()


def test_due_dates_use_the_local_day() -> None:
    """23:30 UTC is already the next day in Warsaw: the task is due on the local date."""
    warsaw = timezone(timedelta(hours=1))
    late = datetime(2026, 11, 30, 23, 30, tzinfo=UTC)
    result = evaluate(inputs(now=late, moisture=12.0, moisture_reported_at=late, local_tz=warsaw))
    assert result.tasks[0].due == date(2026, 12, 1)


def test_water_and_check_tasks_carry_the_numbers_for_their_text() -> None:
    start = NOW - timedelta(hours=20)
    calibrated = {"learned_threshold": 24.3, "cycles": 3, "cycle_start": NOW - timedelta(days=9)}
    water = evaluate(inputs(moisture=19.0, dry_since=start, **calibrated)).tasks[0]
    assert water.reasons == ("below_threshold", "learned")
    assert dict(water.details) == {"moisture": 19.0, "threshold": 24.3, "floor": 10.0}
    manual = evaluate(inputs(moisture=19.0, dry_since=start, manual_threshold=22.0, **calibrated))
    assert manual.tasks[0].reasons == ("below_threshold", "manual")
    floor = evaluate(
        inputs(moisture=8.0, dry_since=start, below_floor_since=NOW - timedelta(hours=2))
    ).tasks[0]
    assert floor.reasons[0] == "below_safety_floor" and dict(floor.details)["moisture"] == 8.0
    check = evaluate(inputs(moisture=12.0, dry_since=start)).tasks[0]
    assert check.reasons[0] == "below_fallback_level" and dict(check.details)["threshold"] == 20.0


def test_dry_air_without_humidifier_gives_care_that_helps() -> None:
    """D-060: placement advice once, then mite checks and leaf rinses while the air stays dry;
    once the advice is checked off, dry air no longer drives the plant's status."""
    limits = {"humidity_min": 60.0, "temperature_min": 18.0, "temperature_max": 30.0}
    dry = AirResult(humidity_7d=36.0, humidity_24h=35.0, problems=(AirProblem.TOO_DRY,))
    ok = evaluate(inputs())
    room = {AirProblem.TOO_DRY: "sensor.room_humidity"}

    def care(days: float, **kw: object) -> tuple[PlantStatus, list[TaskCandidate]]:
        result, _ = add_care(
            ok,
            plant_id="p1",
            now=NOW + timedelta(days=days),
            air=dry,
            air_since={"air_too_dry": NOW},
            routine_tasks=[],
            air_sensors=room,
            **(limits | kw),  # type: ignore[arg-type]
        )
        return result.status, list(result.tasks)

    status, tasks = care(0)
    assert status is PlantStatus.AIR_TOO_DRY
    [advice] = tasks
    assert advice.reasons == ("air_too_dry", "no_humidifier")
    assert care(0, humidifier=True)[1][0].reasons == ("air_too_dry",)

    # Checked off: the episode is acknowledged, the status follows the soil again.
    status, tasks = care(0, acknowledged={"air_too_dry": NOW})
    assert status is PlantStatus.OK and [t.task_type for t in tasks] == [TaskType.AIR]

    # A week in: a spider mite check for the room; two weeks: also a leaf rinse.
    _, week = care(7.5, acknowledged={"air_too_dry": NOW})
    mites = next(t for t in week if t.task_type is TaskType.CHECK_PESTS)
    assert mites.reasons == ("spider_mites",) and mites.group == "sensor.room_humidity"
    assert mites.due == (NOW + timedelta(days=7)).date() and mites.severity is Severity.INFO
    assert not any(t.task_type is TaskType.CLEAN for t in week)
    _, fortnight = care(14.5, acknowledged={"air_too_dry": NOW})
    rinse = next(t for t in fortnight if t.task_type is TaskType.CLEAN)
    assert rinse.reasons == ("rinse_leaves",)
    assert {t.key for t in fortnight if t.task_type is TaskType.CHECK_PESTS} != {mites.key}
    brush = care(14.5, wet_leaves_ok=False)[1]
    assert next(t for t in brush if t.task_type is TaskType.CLEAN).reasons == ("brush_leaves",)
    # A plant with its own leaf-cleaning routine gets no extra rinse.
    assert not any(t.task_type is TaskType.CLEAN for t in care(14.5, own_leaf_cleaning=True)[1])
    # An old acknowledgement (earlier episode) does not count for a new one.
    assert care(0, acknowledged={"air_too_dry": NOW - timedelta(days=30)})[0] is (
        PlantStatus.AIR_TOO_DRY
    )


def test_room_care_tasks_are_one_occurrence_per_period_for_all_plants() -> None:
    """Review: plants whose dry spells began on different days must share one room task per
    period, or the merged key changes at every plant's boundary and the task keeps returning."""
    limits = {"humidity_min": 50.0, "temperature_min": 18.0, "temperature_max": 30.0}
    dry = AirResult(humidity_7d=36.0, problems=(AirProblem.TOO_DRY,))
    room = {AirProblem.TOO_DRY: "sensor.room_humidity"}

    def tasks(plant: str, since: datetime, now: datetime) -> list[TaskCandidate]:
        result, _ = add_care(
            evaluate(inputs(plant_id=plant, now=now)),
            plant_id=plant,
            now=now,
            air=dry,
            air_since={"air_too_dry": since},
            routine_tasks=[],
            air_sensors=room,
            **limits,  # type: ignore[arg-type]
        )
        return [t for t in result.tasks if t.task_type is TaskType.CHECK_PESTS]

    a_since, b_since = NOW - timedelta(days=30), NOW - timedelta(days=25)
    keys = set()
    for hours in range(0, 24 * 21, 6):
        now = NOW + timedelta(hours=hours)
        merged = merge_groups(tasks("a", a_since, now) + tasks("b", b_since, now))
        assert len(merged) == 1
        keys.add(merged[0].key)
    assert len(keys) in (3, 4)  # one per week over three weeks, never every few days


def test_room_advice_splits_by_humidifier_choice() -> None:
    limits = {"humidity_min": 50.0, "temperature_min": 18.0, "temperature_max": 30.0}
    dry = AirResult(humidity_7d=36.0, problems=(AirProblem.TOO_DRY,))
    room = {AirProblem.TOO_DRY: "sensor.room_humidity"}
    found = []
    for plant, humidifier in (("a", True), ("b", False)):
        result, _ = add_care(
            evaluate(inputs(plant_id=plant)),
            plant_id=plant,
            now=NOW,
            air=dry,
            air_since={},
            routine_tasks=[],
            air_sensors=room,
            humidifier=humidifier,
            **limits,  # type: ignore[arg-type]
        )
        found += [t for t in result.tasks if t.task_type is TaskType.AIR]
    merged = merge_groups(found)
    assert sorted(t.reasons for t in merged) == [("air_too_dry",), ("air_too_dry", "no_humidifier")]
    assert len({t.key for t in merged}) == 2


def test_a_weak_watering_starts_the_task_at_the_new_cycle() -> None:
    """Seen after installing v0.7.0: a weak watering did not end the old dry spell, so the
    "check the soil" task of the new cycle was dated two days before the watering."""
    old_spell = NOW - timedelta(days=2)
    watered = NOW - timedelta(hours=6)
    calibrated = {"learned_threshold": 23.0, "cycles": 3, "cycle_start": watered}
    check = evaluate(inputs(moisture=22.0, dry_since=old_spell, **calibrated)).tasks[0]
    assert check.reasons == ("low_after_watering",)
    assert check.started == watered and check.due == watered.date()
    # A day later still low: "water", dated from the watering, not from the old spell.
    tomorrow = NOW + timedelta(days=1)
    later = evaluate(
        inputs(
            now=tomorrow,
            moisture=21.0,
            moisture_reported_at=tomorrow,
            dry_since=old_spell,
            **calibrated,
        )
    ).tasks[0]
    assert later.task_type is TaskType.WATER and later.started == watered
    # Without a new cycle the old spell still dates the task.
    same_cycle = {**calibrated, "cycle_start": NOW - timedelta(days=9)}
    assert evaluate(inputs(moisture=19.0, dry_since=old_spell, **same_cycle)).tasks[0].started == (
        old_spell
    )
