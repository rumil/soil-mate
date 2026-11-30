"""One coordinator per plant: recompute on sensor changes (debounced) and every 30 minutes.

Each refresh reads the new hourly statistics of the plant's soil sensor (at startup: 120 days, to
calibrate the pot from history), learns the pot in an executor (detection, cycles, threshold,
forecast), stores new detected waterings and evaluates the status in the event loop.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import partial

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    BOOTSTRAP,
    CONF_STALE_HOURS,
    DEFAULT_STALE_HOURS,
    DOMAIN,
    HISTORY_OVERLAP,
    REFRESH_COOLDOWN_S,
    UPDATE_INTERVAL,
)
from .core import events as ev
from .core import tasks as tk
from .core.assignments import Role
from .core.detection import HourStat
from .core.pot import PotModel, analyze, detection_id
from .core.profile import CareProfile
from .core.status import PlantInputs, PlantResult, evaluate
from .history import async_hourly
from .manager import PlantConfig, SoilMateManager

# Detections newer than this are announced on the bus; older ones are history from the bootstrap.
ANNOUNCE_WITHIN = timedelta(hours=24)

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
    pot: PotModel = field(default_factory=PotModel)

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


def missing_since(hass: HomeAssistant, entity_id: str | None, default: datetime) -> datetime:
    """When a sensor without a usable value lost it (its last change), else ``default``."""
    state = hass.states.get(entity_id) if entity_id else None
    return state.last_changed if state is not None else default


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
        self._hours: dict[datetime, HourStat] = {}
        self._read_until: datetime | None = None
        self.pot = PotModel()
        self._closing = False
        self._started = dt_util.utcnow()
        self._last_report: datetime | None = None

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

    @property
    def hours(self) -> dict[datetime, HourStat]:
        """Cached hourly history of the plant's soil sensor."""
        return self._hours

    async def async_shutdown(self) -> None:
        self._closing = True
        await super().async_shutdown()

    async def _async_update_data(self) -> PlantSnapshot:
        now = dt_util.utcnow()
        plant = self.manager.plant(self.plant_id)
        if not plant.archived and Role.SOIL_MOISTURE in plant.sensors:
            await self._async_learn(now, plant)
        if self._closing and self.data is not None:
            return self.data  # unloading: no more writes to the store
        return self.compute(now)

    async def _async_read_history(self, now: datetime) -> list[datetime]:
        """Merge new hourly statistics into the cache; returns calibration resets."""
        segments, resets = self.manager.soil_segments(self.plant_id, now - BOOTSTRAP)
        read_from = self._read_until - HISTORY_OVERLAP if self._read_until else None
        for entity_id, start, end in segments:
            if read_from is not None and end is not None and end < read_from:
                continue
            begin = max(start, read_from) if read_from else start
            for hour in await async_hourly(self.hass, entity_id, begin, end):
                if hour.start >= start and (end is None or hour.start < end):
                    self._hours[hour.start] = hour
        self._read_until = now
        oldest = now - BOOTSTRAP
        for start in [s for s in self._hours if s < oldest]:
            del self._hours[start]
        return resets

    async def _async_learn(self, now: datetime, plant: PlantConfig) -> None:
        manager = self.manager
        first = self._read_until is None
        resets = await self._async_read_history(now)
        events = manager.events(self.plant_id)
        resets += [e.at for e in events if e.event_type is ev.EventType.REPOTTING]
        hours = [self._hours[k] for k in sorted(self._hours)]
        if not hours:
            self.pot = PotModel()
            return
        self.pot = await self.hass.async_add_executor_job(
            partial(
                analyze,
                self.plant_id,
                hours,
                now,
                style=manager.profile(plant).watering_style,
                waterings=[e.at for e in events if e.event_type is ev.EventType.WATERING],
                known_ids=manager.known_event_ids(self.plant_id),
                resets=resets,
                floor=plant.safety_floor,
                manual=plant.manual_threshold,
            )
        )
        if self._closing:
            return
        seeds = [(detection_id(self.plant_id, d.at), d.at) for d in self.pot.new_detections]
        recent = [s for s in seeds if not first and now - s[1] <= ANNOUNCE_WITHIN]
        manager.async_add_detections(
            self.plant_id, [s for s in seeds if s not in recent], announce=False
        )
        manager.async_add_detections(self.plant_id, recent, announce=True)

    @callback
    def async_recompute(self) -> None:
        """Recompute now (after a care event or task change), without waiting for the debounce."""
        self.async_set_updated_data(self.compute(dt_util.utcnow()))
        # A recorded watering or repotting changes the cycles: learn again soon.
        self.hass.async_create_task(self.async_request_refresh(), eager_start=True)

    def compute(self, now: datetime) -> PlantSnapshot:
        manager = self.manager
        plant = manager.plant(self.plant_id)
        profile = manager.profile(plant)
        events = manager.events(self.plant_id)
        last_watering = ev.last(events, ev.EventType.WATERING)
        soil = plant.sensors.get(Role.SOIL_MOISTURE)
        moisture, reported_at = numeric_state(self.hass, soil)
        lost: datetime | None = None
        if moisture is not None:
            self._last_report = reported_at
        else:
            # The last real report we saw, else when the value went missing (restart).
            lost = self._last_report or missing_since(self.hass, soil, self._started)
            if self._hours and self.pot.level is not None:
                # Last hourly level from history until the sensor reports again (restart).
                moisture = self.pot.level
                reported_at = max(self._hours) + timedelta(hours=1)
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
                cycles=self.pot.cycles_since_reset,
                learned_threshold=self.pot.threshold,
                forecast=self.pot.forecast,
                cycle_start=self.pot.cycle_start,
                missing_since=lost,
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
            pot=self.pot,
        )
