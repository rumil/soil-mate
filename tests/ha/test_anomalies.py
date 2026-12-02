"""Anomalies in Home Assistant: bus events, the event entity, tasks and the switches (D-053, D-073)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.soil_mate import coordinator as coordinator_module
from custom_components.soil_mate.const import EVENT_ANOMALY, EVENT_TASK_DUE
from custom_components.soil_mate.core.anomalies import (
    Anomaly,
    AnomalyInputs,
    AnomalySeverity,
    AnomalyType,
)

from .conftest import FakeSensor, plant_subentry
from .test_plants import complete_task, entity, open_tasks, setup


@pytest.fixture
def wet_for_long(monkeypatch: pytest.MonkeyPatch) -> list[AnomalySeverity]:
    """Soil wet for too long, whatever the curve (detection itself is tested in core)."""
    severity = [AnomalySeverity.WARNING]

    def detect(_: AnomalyInputs, enabled: frozenset[AnomalyType] | None = None) -> list[Anomaly]:
        found = Anomaly(
            AnomalyType.WET_TOO_LONG,
            severity[0],
            "2026-11-18T10:00",
            (("days", 12), ("limit", 10)),
        )
        return [found] if enabled is None or found.kind in enabled else []

    monkeypatch.setattr(coordinator_module, "detect_anomalies", detect)
    return severity


async def test_anomaly_task_event_entity_and_once_only(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
    wet_for_long: list[AnomalySeverity],
) -> None:
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture="40")
    anomalies: list = []
    due: list = []
    hass.bus.async_listen(EVENT_ANOMALY, anomalies.append)
    hass.bus.async_listen(EVENT_TASK_DUE, due.append)
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    await setup(hass, entry)
    status = hass.states.get(entity(hass, entry, "p1", "sensor:status"))
    assert status.state == "too_wet" and "wet_too_long" in status.attributes["reasons"]
    assert len(await open_tasks(hass)) == 1
    assert [e.data["anomaly"] for e in anomalies] == ["wet_too_long"]
    assert anomalies[0].data["severity"] == "warning" and anomalies[0].data["plant"] == "Lily"
    assert [e.data["task_type"] for e in due] == ["check_soil"]
    devices = entry.runtime_data.manager.device_ids(["p1"])
    assert due[0].data["device_ids"] == devices and anomalies[0].data["device_id"] == devices[0]
    activity = next(s for s in hass.states.async_all("event"))
    assert activity.attributes["event_type"] in ("task_due", "anomaly")

    # Checked off: the status follows the soil, the anomaly stays in the reasons (D-092).
    attention_id = entity(hass, entry, "p1", "binary_sensor:needs_attention")
    assert hass.states.get(attention_id).state == "on"
    (task,) = await open_tasks(hass)
    await complete_task(hass, task["key"])
    status = hass.states.get(entity(hass, entry, "p1", "sensor:status"))
    assert status.state == "ok" and "wet_too_long" in status.attributes["reasons"]
    assert hass.states.get(attention_id).state == "off"

    # Further refreshes, a restart and a higher severity of the same episode announce nothing new.
    wet_for_long[0] = AnomalySeverity.CRITICAL
    freezer.tick(timedelta(hours=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(anomalies) == 1 and len(due) == 1

    # Switched off per plant: no anomaly task, no "too wet".
    hass.config_entries.async_update_subentry(
        entry,
        entry.subentries["p1"],
        data=entry.subentries["p1"].data | {"anomaly_warnings": False},
    )
    await hass.async_block_till_done()
    assert await open_tasks(hass) == []
    assert hass.states.get(entity(hass, entry, "p1", "sensor:status")).state == "ok"


async def test_anomaly_switched_off_globally(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
    wet_for_long: list[AnomalySeverity],
) -> None:
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture="40")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        ),
        options={"anomalies": ["weak_watering"]},
    )
    await setup(hass, entry)
    assert hass.states.get(entity(hass, entry, "p1", "sensor:status")).state == "ok"
    assert await open_tasks(hass) == []
