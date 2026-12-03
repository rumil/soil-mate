"""One coordinator per plant: recompute on sensor changes (debounced) and every 30 minutes.

Each refresh reads the new hourly statistics of the plant's soil sensor (at startup: 120 days, to
calibrate the pot from history), learns the pot in an executor (detection, cycles, threshold,
forecast), stores new detected waterings and evaluates the status in the event loop.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from functools import partial

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    AIR_HISTORY,
    BOOTSTRAP,
    CONF_AIR_WARNINGS,
    CONF_ANOMALIES,
    CONF_ROUTINE_TASKS,
    DOMAIN,
    HISTORY_OVERLAP,
    REFRESH_COOLDOWN_S,
    UPDATE_INTERVAL,
)
from .core import events as ev
from .core import fertilizer as fz
from .core import manual as mn
from .core import routines as rt
from .core import tasks as tk
from .core.air import AirResult, evaluate_air
from .core.anomalies import Anomaly, AnomalyInputs, AnomalyType, detect_anomalies
from .core.assignments import Role
from .core.detection import HourStat
from .core.pot import ForecastTarget, PotModel, analyze, detection_id
from .core.profile import CareProfile
from .core.status import (
    PlantInputs,
    PlantResult,
    add_care,
    evaluate,
    manual_result,
    resolve,
    with_anomalies,
)
from .history import async_hourly
from .manager import PlantConfig, SoilMateManager
from .photos import StoredPhoto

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
    air: AirResult | None = None
    scheduled: tuple[rt.RoutineDue, ...] = ()
    anomalies: tuple[Anomaly, ...] = ()
    # Since when the soil sensor has no value; the last known level stands in meanwhile (D-072).
    no_data_since: datetime | None = None
    photo: StoredPhoto | None = None  # species photo, when photos are on (D-077)
    fertilizer: fz.FertilizerState | None = None  # estimated level (D-093)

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
        # The last live reading and its report time: stands in when the value goes missing and
        # there is no hourly history yet (D-072).
        self._last_live: tuple[float, datetime] | None = None
        self._air: dict[Role, dict[datetime, HourStat]] = {}
        # Hourly soil conductivity, read with the moisture (D-093), and what it says.
        self._ec_hours: dict[datetime, HourStat] = {}
        self.ec = fz.EcEvidence(fz.EcUse.WAITING)
        self._air_read_until: datetime | None = None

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
        if not plant.archived and self._air_enabled(plant):
            await self._async_read_air(now, plant)
        if self._closing and self.data is not None:
            return self.data  # unloading: no more writes to the store
        return self.compute(now)

    def _air_enabled(self, plant: PlantConfig) -> bool:
        return bool(self.manager.entry.options.get(CONF_AIR_WARNINGS, True)) and plant.air_warnings

    @staticmethod
    def air_roles(plant: PlantConfig) -> dict[Role, str]:
        """Humidity, and air temperature (the soil sensor's temperature as a fallback)."""
        roles: dict[Role, str] = {}
        if humidity := plant.sensors.get(Role.AIR_HUMIDITY):
            roles[Role.AIR_HUMIDITY] = humidity
        if temperature := plant.sensors.get(Role.AIR_TEMPERATURE) or plant.sensors.get(
            Role.SOIL_TEMPERATURE
        ):
            roles[Role.AIR_TEMPERATURE] = temperature
        return roles

    async def _async_read_air(self, now: datetime, plant: PlantConfig) -> None:
        """Hourly air statistics for the 7-day and 24-hour averages."""
        start = (
            self._air_read_until - HISTORY_OVERLAP if self._air_read_until else now - AIR_HISTORY
        )
        for role, entity_id in self.air_roles(plant).items():
            cache = self._air.setdefault(role, {})
            for hour in await async_hourly(self.hass, entity_id, start):
                cache[hour.start] = hour
            for old in [k for k in cache if k < now - AIR_HISTORY]:
                del cache[old]
        self._air_read_until = now

    def _air_hours(self, role: Role) -> list[HourStat]:
        cache = self._air.get(role, {})
        return [cache[k] for k in sorted(cache)]

    async def _async_read_history(self, now: datetime) -> list[datetime]:
        """Merge new hourly statistics into the cache; returns calibration resets."""
        read_from = self._read_until - HISTORY_OVERLAP if self._read_until else None
        segments, resets = self.manager.soil_segments(self.plant_id, now - BOOTSTRAP)
        await self._async_read_segments(segments, read_from, self._hours)
        ec_segments, _ = self.manager.soil_segments(
            self.plant_id, now - BOOTSTRAP, Role.CONDUCTIVITY
        )
        await self._async_read_segments(ec_segments, read_from, self._ec_hours)
        self._read_until = now
        oldest = now - BOOTSTRAP
        for cache in (self._hours, self._ec_hours):
            for start in [s for s in cache if s < oldest]:
                del cache[start]
        return resets

    async def _async_read_segments(
        self,
        segments: list[tuple[str, datetime, datetime | None]],
        read_from: datetime | None,
        cache: dict[datetime, HourStat],
    ) -> None:
        for entity_id, start, end in segments:
            if read_from is not None and end is not None and end < read_from:
                continue
            begin = max(start, read_from) if read_from else start
            for hour in await async_hourly(self.hass, entity_id, begin, end):
                if hour.start >= start and (end is None or hour.start < end):
                    cache[hour.start] = hour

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
        last_fertilizing = ev.last(events, ev.EventType.FERTILIZING)
        self.ec = await self.hass.async_add_executor_job(
            fz.ec_evidence,
            hours,
            [self._ec_hours[k] for k in sorted(self._ec_hours)],
            last_fertilizing.at if last_fertilizing else None,
            now,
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
        no_data_since: datetime | None = None
        if moisture is not None and reported_at is not None:
            self._last_live = (moisture, reported_at)
        elif soil is not None:
            # No value (unknown/unavailable, or not restored yet after a start): the last known
            # level stands in, so the status and its tasks stay (D-072). The hourly level first,
            # as it is filtered for single dropouts (D-036); else the last live reading.
            no_data_since = missing_since(self.hass, soil, self._started)
            if self._hours and self.pot.level is not None:
                moisture = self.pot.level
                reported_at = max(self._hours) + timedelta(hours=1)
            elif self._last_live is not None:
                moisture, reported_at = self._last_live
        record = manager.store.plant(self.plant_id)
        if soil is None:
            return self._compute_manual(now, plant, profile, events)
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
                archived=plant.archived,
                dry_since=record.dry_since,
                below_floor_since=record.below_floor_since,
                safety_floor=plant.safety_floor,
                cycles=self.pot.cycles_since_reset,
                learned_threshold=self.pot.threshold,
                forecast=self.pot.forecast,
                cycle_start=self.pot.cycle_start,
                last_check=checks[-1] if (checks := manager.checks(self.plant_id)) else None,
                local_tz=dt_util.get_default_time_zone(),
            )
        )
        manager.async_set_spells(self.plant_id, result.dry_since, result.below_floor_since)
        return self._finish(
            now, plant, profile, events, result, moisture, reported_at, no_data_since
        )

    def _compute_manual(
        self, now: datetime, plant: PlantConfig, profile: CareProfile, events: list[ev.CareEvent]
    ) -> PlantSnapshot:
        """A plant without a soil sensor: "check the soil" on an estimate (D-047)."""
        manager = self.manager
        added = manager.async_plant_added(self.plant_id, now)
        species = mn.Species(
            float(profile["base_drying_days"]),
            profile.watering_style,
            frozenset(profile["dormancy_months"]),
            bool(profile["dormancy_reduce_watering"]),
        )
        waterings = [e.at for e in events if e.event_type is ev.EventType.WATERING]
        plan = mn.next_check(waterings, manager.checks(self.plant_id), added, species, plant.pot)
        result = manual_result(
            self.plant_id,
            now,
            plan,
            archived=plant.archived,
            local_tz=dt_util.get_default_time_zone(),
        )
        if result.tasks:
            style = profile.watering_style.value
            result = replace(
                result,
                tasks=tuple(replace(t, reasons=(*t.reasons, style)) for t in result.tasks),
            )
        self.pot = PotModel(
            cycles_since_reset=plan.learned_cycles,
            forecast=result.forecast,
            forecast_target=ForecastTarget.CHECK_SOIL,
        )
        return self._finish(now, plant, profile, events, result, None, None)

    def _finish(  # noqa: PLR0917 (private continuation of compute)
        self,
        now: datetime,
        plant: PlantConfig,
        profile: CareProfile,
        events: list[ev.CareEvent],
        result: PlantResult,
        moisture: float | None,
        reported_at: datetime | None,
        no_data_since: datetime | None = None,
    ) -> PlantSnapshot:
        manager = self.manager
        today = dt_util.as_local(now).date()
        added = dt_util.as_local(manager.async_plant_added(self.plant_id, now)).date()
        scheduled: list[rt.RoutineDue] = []
        routines = plant_routines(plant, profile)
        if not plant.archived and manager.entry.options.get(CONF_ROUTINE_TASKS, True):
            scheduled = rt.schedule(routines, routine_last_done(events, plant, routines), added)
        mode = rt.FertilizingMode(plant.fertilizing_mode)
        air = None
        if not plant.archived and self._air_enabled(plant):
            air = evaluate_air(
                now,
                self._air_hours(Role.AIR_HUMIDITY),
                self._air_hours(Role.AIR_TEMPERATURE),
                humidity_min=profile["air_humidity_min"],
                temperature_min=profile["temperature_min"],
                temperature_max=profile["temperature_max"],
            )
        result, air_since = add_care(
            result,
            plant_id=self.plant_id,
            now=now,
            air=air,
            air_since=manager.store.plant(self.plant_id).air_since,
            routine_tasks=fz.with_kind(rt.candidates(self.plant_id, scheduled, today), mode),
            humidity_min=profile["air_humidity_min"],
            temperature_min=profile["temperature_min"],
            temperature_max=profile["temperature_max"],
            local_tz=dt_util.get_default_time_zone(),
            acknowledged=manager.store.plant(self.plant_id).air_acknowledged,
            humidifier=plant.humidifier,
            wet_leaves_ok=bool(profile["wet_leaves_ok"]),
            own_leaf_cleaning=plant.clean_days > 0
            and bool(manager.entry.options.get(CONF_ROUTINE_TASKS, True)),
        )
        manager.async_set_air_since(self.plant_id, air_since)
        fertilize_due = next(
            (s.due for s in scheduled if s.routine.routine_id == "fertilize"), None
        )
        result = replace(
            result,
            tasks=fz.sync_with_watering(result.tasks, mode=mode, due=fertilize_due, today=today),
        )
        anomalies = self._anomalies(now, plant, profile)
        if anomalies:
            result = with_anomalies(result, self.plant_id, anomalies, dt_util.as_local(now).date())
        manager.async_announce_anomalies(self.plant_id, anomalies)
        states = manager.task_states(self.plant_id)
        # A checked-off task no longer sets the status or "needs attention" (D-092).
        result = resolve(result, {k for k, s in states.items() if s.status is tk.TaskStatus.DONE})
        manager.async_set_task_states(
            self.plant_id, tk.touch_and_prune(states, result.tasks, today)
        )
        return PlantSnapshot(
            plant=plant,
            profile=profile,
            result=result,
            moisture=moisture,
            moisture_reported_at=reported_at,
            last_watering=ev.last(events, ev.EventType.WATERING),
            last_fertilizing=ev.last(events, ev.EventType.FERTILIZING),
            pot=self.pot,
            air=air,
            scheduled=tuple(scheduled),
            anomalies=tuple(anomalies),
            no_data_since=no_data_since,
            photo=manager.plant_photo(plant),
            fertilizer=None if plant.archived else self._fertilizer(plant, routines, events, today),
        )

    def _fertilizer(
        self,
        plant: PlantConfig,
        routines: list[rt.Routine],
        events: list[ev.CareEvent],
        today: date,
    ) -> fz.FertilizerState | None:
        routine = next((r for r in routines if r.routine_id == "fertilize"), None)
        if routine is None:
            return None
        last = ev.last(events, ev.EventType.FERTILIZING)
        season = routine.months if routine.months is not None else frozenset(range(1, 13))
        has_ec = Role.CONDUCTIVITY in plant.sensors
        return fz.fertilizer_state(
            mode=rt.FertilizingMode(plant.fertilizing_mode),
            last_fertilized=last.at if last else None,
            today=today,
            period_days=routine.interval_days,
            allowed_months=season - routine.pause_months,
            rest_months=self.manager.profile(plant)["dormancy_months"],
            evidence=self.ec if has_ec else None,
        )

    def _anomalies(self, now: datetime, plant: PlantConfig, profile: CareProfile) -> list[Anomaly]:
        if plant.archived or not plant.anomaly_warnings:
            return []
        if Role.SOIL_MOISTURE not in plant.sensors:
            return []  # both anomalies are about the soil sensor's curve
        known = {t.value for t in AnomalyType}
        chosen = self.manager.entry.options.get(CONF_ANOMALIES, list(known))
        enabled = frozenset(AnomalyType(k) for k in chosen if k in known)
        pot = self.pot
        return detect_anomalies(
            AnomalyInputs(
                now=now,
                sensitivity=profile.sensitivity,
                cycle_start=pot.cycle_start,
                cycle_plateau=pot.cycle_plateau,
                level=pot.level,
                rises=pot.rises,
            ),
            enabled,
        )


ROUTINE_EVENTS = {
    ev.EventType.FERTILIZING: "fertilize",
    ev.EventType.REPOTTING: "repot",
    ev.EventType.ROTATING: "rotate",
    ev.EventType.CLEANING: "clean",
}


def plant_routines(plant: PlantConfig, profile: CareProfile) -> list[rt.Routine]:
    """Routines from the plant's settings, with the species profile for the defaults."""
    mode = rt.FertilizingMode(plant.fertilizing_mode)
    return rt.plant_routines(
        fertilizing_mode=mode,
        fertilizing_days=plant.fertilizing_days
        or (profile["fertilizing_interval_days"] if mode is rt.FertilizingMode.LIQUID else None),
        fertilizing_months=profile["fertilizing_months"],
        rest_months=profile["dormancy_months"],
        no_fertilizing_in_rest=bool(profile["dormancy_no_fertilizing"]),
        repot_months=profile["repot_interval_months"]
        if plant.repot_months is None
        else plant.repot_months,
        rotate_days=plant.rotate_days,
        clean_days=plant.clean_days,
        custom_name=plant.custom_name,
        custom_days=plant.custom_days,
        pause_in_rest=plant.pause_in_rest,
    )


def routine_last_done(
    events: list[ev.CareEvent], plant: PlantConfig, routines: list[rt.Routine]
) -> dict[str, date]:
    pairs: list[tuple[str, datetime]] = []
    for event in events:
        if (routine_id := ROUTINE_EVENTS.get(event.event_type)) is not None:
            pairs.append((routine_id, dt_util.as_local(event.at)))
        elif event.event_type is ev.EventType.CUSTOM and event.note == plant.custom_name:
            pairs.append(("custom", dt_util.as_local(event.at)))
    return rt.last_done_dates(pairs, routines)
