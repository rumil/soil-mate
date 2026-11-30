"""One coordinator per plant: recompute on sensor changes (debounced) and every 30 minutes."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_STALE_HOURS,
    DEFAULT_STALE_HOURS,
    DOMAIN,
    REFRESH_COOLDOWN_S,
    UPDATE_INTERVAL,
)
from .core import events as ev
from .core import tasks as tk
from .core.assignments import Role
from .core.profile import CareProfile
from .core.status import PlantInputs, PlantResult, evaluate
from .manager import PlantConfig, SoilMateManager

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PlantSnapshot:
    """Result of one recalculation plus the inputs worth showing."""

    plant: PlantConfig
    profile: CareProfile
    result: PlantResult
    moisture: float | None
    moisture_reported_at: datetime | None
    last_watering: ev.CareEvent | None
    last_fertilizing: ev.CareEvent | None

    @property
    def tasks(self) -> tuple[tk.TaskCandidate, ...]:
        return self.result.tasks


def numeric_state(
    hass: HomeAssistant, entity_id: str | None
) -> tuple[float | None, datetime | None]:
    """Value and last report time of a numeric sensor, or (None, None)."""
    if not entity_id or (state := hass.states.get(entity_id)) is None:
        return None, None
    if state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None, None
    try:
        return float(state.state), state.last_reported
    except ValueError:
        return None, None


class PlantCoordinator(DataUpdateCoordinator[PlantSnapshot]):
    """Recomputes a plant's status. All inputs are local; nothing here does I/O."""

    def __init__(self, hass: HomeAssistant, manager: SoilMateManager, plant_id: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=manager.entry,
            name=f"{DOMAIN} {plant_id}",
            update_interval=UPDATE_INTERVAL,
            request_refresh_debouncer=Debouncer(
                hass, _LOGGER, cooldown=REFRESH_COOLDOWN_S, immediate=False
            ),
            always_update=False,
        )
        self.manager = manager
        self.plant_id = plant_id

    async def _async_setup(self) -> None:
        plant = self.manager.plant(self.plant_id)
        tracked = [e for e in plant.sensors.values() if e]
        if tracked and not plant.archived:
            self.config_entry.async_on_unload(  # type: ignore[union-attr]
                async_track_state_change_event(self.hass, tracked, self._async_sensor_changed)
            )

    @callback
    def _async_sensor_changed(self, event: Event[EventStateChangedData]) -> None:
        self.hass.async_create_task(self.async_request_refresh(), eager_start=True)

    async def _async_update_data(self) -> PlantSnapshot:
        return self.compute(dt_util.utcnow())

    @callback
    def async_recompute(self) -> None:
        """Recompute now (after a care event or task change), without waiting for the debounce."""
        self.async_set_updated_data(self.compute(dt_util.utcnow()))

    def compute(self, now: datetime) -> PlantSnapshot:
        manager = self.manager
        plant = manager.plant(self.plant_id)
        profile = manager.profile(plant)
        events = manager.events(self.plant_id)
        last_watering = ev.last(events, ev.EventType.WATERING)
        moisture, reported_at = numeric_state(self.hass, plant.sensors.get(Role.SOIL_MOISTURE))
        stale_hours = manager.entry.options.get(CONF_STALE_HOURS, DEFAULT_STALE_HOURS)
        record = manager.store.plant(self.plant_id)
        result = evaluate(
            PlantInputs(
                plant_id=self.plant_id,
                now=now,
                profile=profile,
                has_soil_sensor=Role.SOIL_MOISTURE in plant.sensors,
                moisture=moisture,
                moisture_reported_at=reported_at,
                last_watering=last_watering,
                manual_threshold=plant.manual_threshold,
                stale_after=timedelta(hours=stale_hours),
                archived=plant.archived,
                dry_since=record.dry_since,
                below_floor_since=record.below_floor_since,
                safety_floor=plant.safety_floor,
            )
        )
        manager.async_set_spells(self.plant_id, result.dry_since, result.below_floor_since)
        today = dt_util.as_local(now).date()
        manager.async_set_task_states(
            self.plant_id,
            tk.touch_and_prune(manager.task_states(self.plant_id), result.tasks, today),
        )
        return PlantSnapshot(
            plant=plant,
            profile=profile,
            result=result,
            moisture=moisture,
            moisture_reported_at=reported_at,
            last_watering=last_watering,
            last_fertilizing=ev.last(events, ev.EventType.FERTILIZING),
        )
