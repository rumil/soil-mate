"""End to end: hourly statistics in the recorder -> calibrated pot, forecast, calendar (M2)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder import Recorder
from homeassistant.components.recorder.models import StatisticData, StatisticMetaData
from homeassistant.components.recorder.models.statistics import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.components.recorder.common import async_wait_recording_done

from custom_components.soil_mate.const import DOMAIN, EVENT_RECORDED
from custom_components.soil_mate.core import events as ev
from tools.synthetic import Scenario, simulate

from .conftest import FakeSensor, plant_subentry


def entity(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        key.split(":", maxsplit=1)[0], DOMAIN, f"p1_{key.split(':')[1]}"
    )
    assert entity_id
    return entity_id


async def import_curve(hass: HomeAssistant, entity_id: str, scenario: Scenario) -> list:
    curve = simulate(scenario)
    metadata = StatisticMetaData(
        mean_type=StatisticMeanType.ARITHMETIC,
        has_sum=False,
        name=None,
        source="recorder",
        statistic_id=entity_id,
        unit_class=None,
        unit_of_measurement="%",
    )
    async_import_statistics(
        hass,
        metadata,
        [StatisticData(start=h.start, mean=h.mean, min=h.min, max=h.max) for h in curve.hours],
    )
    await async_wait_recording_done(hass)
    return curve.hours


async def test_history_calibrates_pot_and_forecasts(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    scenario = Scenario(seed=1, days=40)
    hours_count = scenario.days * 24  # one statistics row per hour
    freezer.move_to("2026-10-11 00:30:00+00:00")  # Scenario starts 2026-09-01, 40 days
    probe = make_sensor("a1", moisture="30")
    hours = await import_curve(hass, probe.entities["moisture"], scenario)
    assert len(hours) == hours_count
    hass.states.async_set(
        probe.entities["moisture"],
        str(round(hours[-1].mean)),
        {"device_class": "moisture", "unit_of_measurement": "%"},
    )
    announced: list = []
    hass.bus.async_listen(EVENT_RECORDED, announced.append)
    entry = make_entry(
        plant_subentry(
            "Pilea", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    # Default test species is Spathiphyllum (keep moist).
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    manager = entry.runtime_data.manager
    waterings = [e for e in manager.events("p1") if e.event_type is ev.EventType.WATERING]
    truth = simulate(scenario).truth
    assert len(waterings) == len(truth)
    assert all(e.source is ev.EventSource.DETECTED for e in waterings)
    assert announced == []  # history is not announced as new waterings

    learning = hass.states.get(entity(hass, entry, "sensor:learning_status"))
    assert learning.state == "ready" and learning.attributes["cycles"] >= 2
    threshold = hass.states.get(entity(hass, entry, "sensor:watering_threshold"))
    assert threshold.attributes["kind"] == "learned"
    assert float(threshold.state) >= 15.0  # keep-moist floor
    next_watering = hass.states.get(entity(hass, entry, "sensor:next_watering"))
    assert next_watering.state not in ("unknown", "unavailable")
    assert next_watering.attributes["confidence"] in ("low", "medium", "high")
    rate = hass.states.get(entity(hass, entry, "sensor:drying_rate"))
    assert float(rate.state) > 0
    last = hass.states.get(entity(hass, entry, "sensor:last_watered"))
    assert last.attributes["source"] == "detected"

    calendar_id = next(s.entity_id for s in hass.states.async_all("calendar"))
    result = await hass.services.async_call(
        "calendar",
        "get_events",
        {"start_date_time": "2026-10-10 00:00:00", "end_date_time": "2026-10-31 00:00:00"},
        target={"entity_id": calendar_id},
        blocking=True,
        return_response=True,
    )
    events = result[calendar_id]["events"]  # type: ignore[index]
    status = hass.states.get(entity(hass, entry, "sensor:status")).state
    assert events or status in ("water_now", "check_soil", "water_soon")

    # A false detection deleted by the user never comes back, also after a restart.
    wrong = waterings[0]
    await hass.services.async_call(
        DOMAIN, "delete_event", {"event_id": wrong.event_id}, blocking=True
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    ids = [e.event_id for e in entry.runtime_data.manager.events("p1")]
    assert wrong.event_id not in ids and len(ids) == len(truth) - 1

    # A fresh watering after startup is detected (from the next hourly statistics) and announced.
    last_hour = hours[-1]
    level = round(last_hour.mean)
    new_hours = [
        (level, level - 1, level + 1),
        (level + 20, level, level + 45),
        (level + 16, level + 15, level + 18),
        (level + 15, level + 14, level + 16),
    ]
    metadata = StatisticMetaData(
        mean_type=StatisticMeanType.ARITHMETIC,
        has_sum=False,
        name=None,
        source="recorder",
        statistic_id=probe.entities["moisture"],
        unit_class=None,
        unit_of_measurement="%",
    )
    async_import_statistics(
        hass,
        metadata,
        [
            StatisticData(
                start=last_hour.start + timedelta(hours=k + 1), mean=mean, min=low, max=high
            )
            for k, (mean, low, high) in enumerate(new_hours)
        ],
    )
    await async_wait_recording_done(hass)
    freezer.tick(timedelta(hours=5))
    hass.states.async_set(
        probe.entities["moisture"],
        str(level + 15),
        {"device_class": "moisture", "unit_of_measurement": "%"},
    )
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(announced) == 1 and announced[0].data["event_type"] == "watering"
    last = hass.states.get(entity(hass, entry, "sensor:last_watered"))
    assert last.attributes["source"] == "detected"
    assert hass.states.get(entity(hass, entry, "sensor:status")).state == "ok"


async def test_state_changes_stay_within_budget(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Brief section 13: about 50 state changes per plant per day across all its entities."""
    scenario = Scenario(seed=1, days=40)
    freezer.move_to("2026-10-11 00:30:00+00:00")
    probe = make_sensor("a1", moisture="30")
    hours = await import_curve(hass, probe.entities["moisture"], scenario)
    level = round(hours[-1].mean)
    attrs = {"device_class": "moisture", "unit_of_measurement": "%"}
    hass.states.async_set(probe.entities["moisture"], str(level), attrs)
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)

    registry = er.async_get(hass)
    plant_entities = {
        e.entity_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
        if e.config_subentry_id == "p1"
    }
    changes: list[str] = []

    def count(event) -> None:  # type: ignore[no-untyped-def]
        if event.data["entity_id"] in plant_entities:
            changes.append(event.data["entity_id"])

    hass.bus.async_listen("state_changed", count)
    # A day of MiFlora readings: a report every few minutes, flickering by 1 pp, slowly drying.
    for step in range(24 * 12):
        value = level - step // 72 + (step % 2)
        hass.states.async_set(probe.entities["moisture"], str(value), attrs)
        freezer.tick(timedelta(minutes=5))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert len(changes) <= 50, sorted(set(changes))


async def test_restart_uses_last_hourly_level_until_sensor_reports(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to("2026-10-11 00:30:00+00:00")
    probe = make_sensor("a1", moisture="unavailable")
    await import_curve(hass, probe.entities["moisture"], Scenario(seed=1, days=40))
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    status = hass.states.get(entity(hass, entry, "sensor:status"))
    assert status.state != "check_sensor"
    assert status.attributes["reasons"] != ["waiting_for_data"]  # evaluated from history
    assert hass.states.get(entity(hass, entry, "sensor:learning_status")).state == "ready"


async def test_no_false_sensor_alarm_while_sensors_restore_after_restart(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Observed with v0.6.0: right after a restart plants showed "check the sensor" for about
    90 s, until the debounced refresh after the MiFlora entities restored their values. Before a
    sensor reports after a start, an old hourly level must count neither as silence nor as a
    current reading: Soil Mate waits for data (D-058)."""
    freezer.move_to("2026-10-11 00:30:00+00:00")
    probe = make_sensor("a1")
    await import_curve(hass, probe.entities["moisture"], Scenario(seed=1, days=40))
    freezer.tick(timedelta(hours=14))  # newest hourly statistic is older than stale_after
    hass.states.async_remove(probe.entities["moisture"])  # not restored yet at Soil Mate's start
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    status = hass.states.get(entity(hass, entry, "sensor:status"))
    assert status.state != "check_sensor", status.attributes["reasons"]
    # Review: days-old history must not count as a current reading either (no water task).
    assert status.attributes["reasons"] == ["waiting_for_data"]
    todo_id = next(s.entity_id for s in hass.states.async_all("todo"))
    items = await hass.services.async_call(
        "todo", "get_items", {}, target={"entity_id": todo_id}, blocking=True, return_response=True
    )
    assert items[todo_id]["items"] == []  # type: ignore[index]

    # A sensor that never reports after the start is a real problem once the grace has passed.
    freezer.tick(timedelta(minutes=31))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(entity(hass, entry, "sensor:status")).state == "check_sensor"


async def test_soil_moisture_entity_is_rounded_and_the_live_reading_wins(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Seen after installing v0.7.0: the entity kept an hourly mean such as 30.0108 from the
    startup, because the live reading (30) differed from it by less than the publish step."""
    freezer.move_to("2026-10-11 00:30:00+00:00")
    probe = make_sensor("a1", moisture="unavailable")
    hours = await import_curve(hass, probe.entities["moisture"], Scenario(seed=1, days=40))
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    moisture_id = entity(hass, entry, "sensor:soil_moisture")
    standing_in = hass.states.get(moisture_id).state
    assert standing_in == str(round(float(standing_in), 1))  # no long fractions
    live = round(hours[-1].mean)
    hass.states.async_set(
        probe.entities["moisture"],
        str(live),
        {"device_class": "moisture", "unit_of_measurement": "%"},
    )
    freezer.tick(timedelta(seconds=120))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(moisture_id).state == f"{live:.1f}"
