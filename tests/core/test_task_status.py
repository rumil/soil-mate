"""A need sets the status only while its task is open (D-092).

Once its task is checked off for that occurrence, the status falls back to the next need with an
open task, else to the soil's state without a task; the need stays in the reasons. "Needs
attention" means the plant has an open task.
"""

from datetime import UTC, datetime, timedelta

from custom_components.soil_mate.core.air import AirProblem, AirResult
from custom_components.soil_mate.core.anomalies import Anomaly, AnomalySeverity, AnomalyType
from custom_components.soil_mate.core.forecast import Confidence, Forecast
from custom_components.soil_mate.core.manual import Pot, Species, next_check
from custom_components.soil_mate.core.profile import WateringStyle
from custom_components.soil_mate.core.status import (
    WATERING_SETTLE,
    PlantResult,
    PlantStatus,
    add_care,
    evaluate,
    manual_result,
    resolve,
    with_anomalies,
)
from custom_components.soil_mate.core.tasks import Severity, TaskCandidate, TaskType

from .test_status import NOW, inputs

LIMITS = {"humidity_min": 60.0, "temperature_min": 18.0, "temperature_max": 30.0}
DRY_AIR = AirResult(humidity_7d=37.0, humidity_24h=36.0, problems=(AirProblem.TOO_DRY,))
# The reported case: learned threshold 23.06 %, reading 22 %, checked 21 h after watering.
WATERED = datetime(2026, 11, 29, 15, tzinfo=UTC)
CHECKED = WATERED + timedelta(hours=21)
CALIBRATED = {"learned_threshold": 23.06, "cycles": 3, "cycle_start": WATERED}


def _keys(result: PlantResult) -> set[str]:
    return {t.key for t in result.tasks}


def _with_air(result: PlantResult, now: datetime, *, acknowledged: bool) -> PlantResult:
    since = {"air_too_dry": now - timedelta(days=3)}
    combined, _ = add_care(
        result,
        plant_id="p1",
        now=now,
        air=DRY_AIR,
        air_since=since,
        routine_tasks=[],
        acknowledged=since if acknowledged else {},
        **LIMITS,
    )
    return combined


def test_checked_soil_after_watering_is_water_soon_until_the_day_is_over() -> None:
    now = CHECKED
    checking = _with_air(
        evaluate(inputs(now=now, moisture=22.0, **CALIBRATED)), now, acknowledged=True
    )
    assert checking.status is PlantStatus.CHECK_SOIL and checking.needs_attention
    (check,) = checking.tasks
    assert check.key == "plant:p1:check_soil:cycle-2026-11-29T15:00+00:00"

    checked = resolve(checking, {check.key})
    assert checked.status is PlantStatus.WATER_SOON
    assert checked.reasons == ("low_after_watering", "air_too_dry")
    assert not checked.needs_attention and checked.open_tasks == ()
    assert checked.tasks == checking.tasks  # kept, so the done state is not pruned

    # A day after the watering and still below the threshold: water, a new task.
    later = WATERED + timedelta(hours=24, minutes=1)
    thirsty = resolve(
        _with_air(
            evaluate(inputs(now=later, moisture=22.0, **CALIBRATED)), later, acknowledged=True
        ),
        {check.key},
    )
    assert thirsty.status is PlantStatus.WATER_NOW and thirsty.needs_attention
    (water,) = thirsty.open_tasks
    assert water.task_type is TaskType.WATER and water.key != check.key


def test_a_checked_off_need_gives_way_to_the_next_open_one() -> None:
    now = CHECKED
    checking = _with_air(
        evaluate(inputs(now=now, moisture=22.0, **CALIBRATED)), now, acknowledged=False
    )
    assert checking.status is PlantStatus.CHECK_SOIL
    check = next(t for t in checking.tasks if t.task_type is TaskType.CHECK_SOIL)
    air = next(t for t in checking.tasks if t.task_type is TaskType.AIR)
    # "Water soon" outranks dry air (PRIORITY), but the open air task still needs attention.
    checked = resolve(checking, {check.key})
    assert checked.status is PlantStatus.WATER_SOON and checked.needs_attention
    both = resolve(checking, {check.key, air.key})
    assert both.status is PlantStatus.WATER_SOON and not both.needs_attention
    # Learning, the soil's state without a task is "ok": the open air task sets the status.
    learning = _with_air(
        evaluate(inputs(now=now, moisture=12.0, dry_since=now)), now, acknowledged=False
    )
    soil = next(t for t in learning.tasks if t.task_type is TaskType.CHECK_SOIL)
    assert resolve(learning, {soil.key}).status is PlantStatus.AIR_TOO_DRY
    # Keys of other plants or old occurrences change nothing.
    assert resolve(checking, {"plant:p2:check_soil:x"}).status is PlantStatus.CHECK_SOIL
    assert resolve(checking, {"plant:p2:check_soil:x"}).done == frozenset()


def test_checked_soil_while_learning_is_ok_until_the_next_dry_spell() -> None:
    dry = evaluate(inputs(moisture=12.0, dry_since=NOW - timedelta(hours=5)))
    assert dry.status is PlantStatus.CHECK_SOIL and dry.base is PlantStatus.OK
    checked = resolve(dry, _keys(dry))
    assert checked.status is PlantStatus.OK and checked.reasons == ("below_fallback_level",)
    assert not checked.needs_attention
    # Wet again, then dry again: a new spell, a new task.
    wet = evaluate(inputs(moisture=40.0, dry_since=dry.dry_since))
    assert wet.dry_since is None
    again = resolve(evaluate(inputs(moisture=12.0, dry_since=wet.dry_since)), _keys(dry))
    assert again.status is PlantStatus.CHECK_SOIL and again.needs_attention


def test_water_soon_needs_no_attention() -> None:
    due = NOW + timedelta(hours=10)
    forecast = Forecast(due, due, due, Confidence.MEDIUM, "profile+fit", 2.0)
    base = {"learned_threshold": 22.0, "cycle_start": NOW - timedelta(days=5), "cycles": 3}
    soon = resolve(evaluate(inputs(moisture=24.0, forecast=forecast, **base)), set())
    assert soon.status is PlantStatus.WATER_SOON and not soon.needs_attention


def test_no_soil_task_in_the_first_hour_after_watering() -> None:
    """The sensor may not show the rise yet, and its first readings jump."""
    watered = NOW - timedelta(minutes=10)
    calibrated = {"learned_threshold": 22.0, "cycles": 3, "cycle_start": watered}
    low = {"moisture": 8.0, "below_floor_since": NOW - timedelta(hours=3), "dry_since": NOW}
    settling = evaluate(inputs(**calibrated, **low))
    assert settling.status is PlantStatus.OK and settling.tasks == ()
    assert settling.below_floor_since == low["below_floor_since"]  # the floor spell goes on
    after = NOW + WATERING_SETTLE
    floor = evaluate(inputs(now=after, **calibrated, **low))
    assert floor.status is PlantStatus.WATER_NOW and floor.tasks[0].severity == Severity.CRITICAL
    # Learning pots too: the floor waits the hour.
    learning = evaluate(inputs(cycle_start=watered, **low))
    assert learning.status is PlantStatus.OK and learning.tasks == ()


def test_too_wet_checked_off_falls_back_to_the_soil() -> None:
    wet = Anomaly(AnomalyType.WET_TOO_LONG, AnomalySeverity.WARNING, "e1")
    weak = Anomaly(AnomalyType.WEAK_WATERING, AnomalySeverity.WARNING, "e2")
    result = with_anomalies(evaluate(inputs()), "p1", [wet, weak], NOW.date())
    assert result.status is PlantStatus.TOO_WET and result.needs_attention
    (task,) = result.tasks
    assert task.need == "too_wet"
    checked = resolve(result, {task.key})
    assert checked.status is PlantStatus.OK and not checked.needs_attention
    assert checked.reasons == ("wet_too_long", "weak_watering")


def test_routine_tasks_need_attention_and_only_fertilizing_sets_the_status() -> None:
    def routine(task_type: TaskType) -> TaskCandidate:
        return TaskCandidate(
            f"plant:p1:{task_type.value}:x", "p1", task_type, NOW.date(), Severity.INFO
        )

    rotate, feed = routine(TaskType.ROTATE), routine(TaskType.FERTILIZE)
    ok = evaluate(inputs())
    rotating, _ = add_care(
        ok, plant_id="p1", now=NOW, air=None, air_since={}, routine_tasks=[rotate], **LIMITS
    )
    rotating = resolve(rotating, set())
    assert rotating.status is PlantStatus.OK and rotating.needs_attention
    assert not resolve(rotating, {rotate.key}).needs_attention
    feeding, _ = add_care(
        ok, plant_id="p1", now=NOW, air=None, air_since={}, routine_tasks=[feed], **LIMITS
    )
    assert feeding.status is PlantStatus.FERTILIZE
    fed = resolve(feeding, {feed.key})
    assert fed.status is PlantStatus.OK and fed.reasons == ("fertilize_due",)


def test_manual_check_and_archived() -> None:
    species = Species(7.0, WateringStyle.TOP_DRY, frozenset(), False)
    plan = next_check([NOW], [], NOW, species, Pot())
    due = manual_result("p1", NOW + timedelta(days=30), plan)
    assert due.status is PlantStatus.CHECK_SOIL and due.needs_attention
    assert resolve(due, _keys(due)).status is PlantStatus.OK
    archived = evaluate(inputs(archived=True))
    assert resolve(archived, {"anything"}) is archived and not archived.needs_attention
