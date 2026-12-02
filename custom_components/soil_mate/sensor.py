"""Plant status, history and forecast sensors, plus the global task counters.

The forecast sensors publish a new value only on a meaningful change (next watering moved by at
least two hours, drying rate by 0.3 %/day), so a plant stays well under the recorder budget of
about 50 state changes a day.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import SoilMateConfigEntry
from .const import UPCOMING_DAYS
from .coordinator import PlantCoordinator, PlantSnapshot
from .core.assignments import Role
from .core.events import CareEvent
from .core.fertilizer import FertilizerLevel
from .core.forecast import Forecast
from .core.routines import FertilizingMode
from .core.status import CYCLES_NEEDED, LearningStage, PlantStatus
from .entity import PlantEntity, entry_device_info
from .manager import PlantConfig, SoilMateManager
from .overview import async_labels
from .summary import summary_lines, summary_text

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class PlantSensorDescription(SensorEntityDescription):
    value: Callable[[PlantSnapshot], Any]
    attributes: Callable[[PlantSnapshot], dict[str, Any]] = lambda _: {}
    event: Callable[[PlantSnapshot], CareEvent | None] | None = None
    picture: Callable[[PlantSnapshot], str | None] | None = None
    exists: Callable[[PlantConfig], bool] = lambda _: True


def _photo_attrs(s: PlantSnapshot) -> dict[str, Any]:
    """Where the photo comes from (OpenPlantbook gives no author or licence, D-089)."""
    return {} if s.photo is None else {"photo_source": s.photo.photo.source}


def _event_attrs(event: CareEvent | None) -> dict[str, Any]:
    if event is None:
        return {}
    return {
        "source": event.source.value,
        "confirmed": event.confirmed,
        "user_id": event.user_id,
        "note": event.note,
    }


PLANT_SENSORS: tuple[PlantSensorDescription, ...] = (
    PlantSensorDescription(
        key="status",
        device_class=SensorDeviceClass.ENUM,
        options=[s.value for s in PlantStatus],
        value=lambda s: s.result.status.value,
        attributes=lambda s: (
            {
                "reasons": list(s.result.reasons),
                "threshold": s.result.check_soil_below,
                "threshold_kind": s.result.threshold_kind.value
                if s.result.threshold_kind
                else None,
                "water_now_below": s.result.water_now_below,
                "species": s.profile.scientific_name,
                "profile_verified": s.profile.verified,
                "no_data_since": s.no_data_since.isoformat() if s.no_data_since else None,
            }
            | _photo_attrs(s)
        ),
        picture=lambda s: s.photo.url if s.photo else None,
    ),
    PlantSensorDescription(
        key="last_watered",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda s: s.last_watering.at if s.last_watering else None,
        event=lambda s: s.last_watering,
    ),
    PlantSensorDescription(
        key="last_fertilized",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda s: s.last_fertilizing.at if s.last_fertilizing else None,
        event=lambda s: s.last_fertilizing,
    ),
    PlantSensorDescription(
        key="fertilizer_level",
        device_class=SensorDeviceClass.ENUM,
        options=[level.value for level in FertilizerLevel],
        value=lambda s: s.fertilizer.level.value if s.fertilizer else None,
        attributes=lambda s: (
            {
                "share": s.fertilizer.fraction,
                "days_left": s.fertilizer.days_left,
                "resting": s.fertilizer.resting,
                "ec": s.fertilizer.ec.value,
                "ec_change": s.fertilizer.ec_change,
            }
            if s.fertilizer
            else {}
        ),
        exists=lambda plant: plant.fertilizing_mode != FertilizingMode.OFF,
    ),
    PlantSensorDescription(
        key="learning_status",
        device_class=SensorDeviceClass.ENUM,
        options=[s.value for s in LearningStage],
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda s: s.result.learning.value,
        attributes=lambda s: {"cycles": s.result.cycles, "cycles_needed": CYCLES_NEEDED},
    ),
    PlantSensorDescription(
        key="watering_threshold",
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda s: _round(s.result.check_soil_below),
        attributes=lambda s: {
            "kind": s.result.threshold_kind.value if s.result.threshold_kind else None,
            "wet_anchor": _round(s.pot.anchor),
            "water_now_below": s.result.water_now_below,
            "last_reset": s.pot.last_reset,
        },
    ),
)

RESCHEDULE = timedelta(hours=2)  # next watering moves only by at least this much
RATE_STEP = 0.3  # %/day


def _round(value: float | None) -> float | None:
    return round(value, 1) if value is not None else None


def _hour(value: datetime) -> datetime:
    return (value + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoilMateConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    manager = entry.runtime_data.manager
    for plant_id, coordinator in manager.coordinators.items():
        async_add_entities(
            [
                PlantSensor(coordinator, d)
                for d in PLANT_SENSORS
                if d.exists(manager.plant(plant_id))
            ],
            config_subentry_id=plant_id,
        )
        async_add_entities(
            [
                NextWateringSensor(coordinator),
                DryingRateSensor(coordinator),
                DaysToWateringSensor(coordinator),
            ],
            config_subentry_id=plant_id,
        )
        if Role.SOIL_MOISTURE in manager.plant(plant_id).sensors:
            async_add_entities([SoilMoistureSensor(coordinator)], config_subentry_id=plant_id)
    async_add_entities(
        [
            TasksTodaySensor(entry.entry_id, manager),
            TasksUpcomingSensor(entry.entry_id, manager),
            SummarySensor(entry.entry_id, manager),
        ]
    )


class PlantSensor(PlantEntity, SensorEntity):
    entity_description: PlantSensorDescription
    # Reasons change with the status; the event details change with every event.
    # The fertilizer share and days change daily; the level carries the meaning (D-093).
    _unrecorded_attributes = frozenset(
        {"reasons", "note", "user_id", "share", "days_left", "ec_change"}
    )

    def __init__(self, coordinator: PlantCoordinator, description: PlantSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._user_name: str | None = None

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.coordinator.data)

    @property
    def entity_picture(self) -> str | None:
        if self.entity_description.picture is None:
            return None
        return self.entity_description.picture(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        snapshot = self.coordinator.data
        attrs = self.entity_description.attributes(snapshot)
        if self.entity_description.event is not None:
            attrs |= _event_attrs(self.entity_description.event(snapshot))
            attrs["by"] = self._user_name
        return attrs

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        await self._async_resolve_user()

    @callback
    def _handle_coordinator_update(self) -> None:
        self.hass.async_create_task(self._async_resolve_user_and_write(), eager_start=True)

    async def _async_resolve_user(self) -> None:
        if self.entity_description.event is None:
            return
        event = self.entity_description.event(self.coordinator.data)
        self._user_name = await self.coordinator.manager.async_user_name(
            event.user_id if event else None
        )

    async def _async_resolve_user_and_write(self) -> None:
        await self._async_resolve_user()
        self.async_write_ha_state()


class TasksTodaySensor(SensorEntity):
    """Number of tasks due today or earlier."""

    _attr_has_entity_name = True
    _attr_translation_key = "tasks_today"
    _attr_should_poll = False

    def __init__(self, entry_id: str, manager: SoilMateManager) -> None:
        self._manager = manager
        self._attr_unique_id = f"{entry_id}_tasks_today"
        self._attr_device_info = entry_device_info(entry_id)

    @property
    def native_value(self) -> int:
        today = dt_util.now().date()
        return sum(1 for t in self._manager.visible_tasks(today) if t.due <= today)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._manager.async_add_task_listener(self.async_write_ha_state))


class NextWateringSensor(PlantEntity, SensorEntity):
    """When the soil is expected to reach the watering threshold (calibrated pots only)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: PlantCoordinator) -> None:
        super().__init__(coordinator, "next_watering")
        self._published: Forecast | None = None
        self._publish(coordinator.data.result.forecast if coordinator.data else None)

    def _publish(self, forecast: Forecast | None) -> None:
        old = self._published
        if (
            forecast is None
            or old is None
            or abs(forecast.due - old.due) >= RESCHEDULE
            or forecast.confidence is not old.confidence
        ):
            self._published = forecast

    @callback
    def _handle_coordinator_update(self) -> None:
        self._publish(self.coordinator.data.result.forecast)
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> datetime | None:
        return _hour(self._published.due) if self._published else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        f = self._published
        if f is None:
            return {}
        target = self.coordinator.data.pot.forecast_target if self.coordinator.data else None
        return {
            "earliest": _hour(f.earliest).isoformat(),
            "latest": _hour(f.latest).isoformat(),
            "confidence": f.confidence.value,
            "method": f.method,
            "target": target.value if target else None,
        }


class DryingRateSensor(PlantEntity, SensorEntity):
    """How fast the soil reading falls in the running cycle, in % per day."""

    _attr_native_unit_of_measurement = "%/d"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: PlantCoordinator) -> None:
        super().__init__(coordinator, "drying_rate")
        self._value: float | None = None
        self._publish()

    def _publish(self) -> None:
        data = self.coordinator.data
        rate = data.pot.rate_per_day if data else None
        if rate is None or self._value is None or abs(rate - self._value) >= RATE_STEP:
            self._value = round(rate, 1) if rate is not None else None

    @callback
    def _handle_coordinator_update(self) -> None:
        self._publish()
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> float | None:
        return self._value


MOISTURE_STEP = 1.5  # pp; MiFlora readings flicker by fractions and single points
DUE_STEP = timedelta(hours=12)  # days to watering follows the forecast only if it moved this much


class SoilMoistureSensor(PlantEntity, SensorEntity):
    """The pot's soil reading on the plant's own device (D-061).

    No state class: the soil sensor's own entity already keeps the statistics. A new state only
    when the reading moved by more than a point, so a flickering sensor stays cheap to record,
    or when a live reading replaces an hourly level from history (D-067). Rounded to 0.1.
    """

    _attr_device_class = SensorDeviceClass.MOISTURE
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: PlantCoordinator) -> None:
        super().__init__(coordinator, "soil_moisture")
        self._value: float | None = None
        self._from_history = False
        self._publish()

    def _publish(self) -> None:
        data = self.coordinator.data
        value = round(data.moisture, 1) if data and data.moisture is not None else None
        from_history = data is not None and data.no_data_since is not None
        if (
            value is None
            or self._value is None
            or (self._from_history and not from_history)
            or abs(value - self._value) >= MOISTURE_STEP
        ):
            self._value, self._from_history = value, from_history

    @callback
    def _handle_coordinator_update(self) -> None:
        self._publish()
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> float | None:
        return self._value


class DaysToWateringSensor(PlantEntity, SensorEntity):
    """Calendar days until the next watering (or soil check): 0 today, also when overdue."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: PlantCoordinator) -> None:
        super().__init__(coordinator, "days_to_watering")
        self._due: datetime | None = None
        self._publish()

    def _publish(self) -> None:
        data = self.coordinator.data
        forecast = data.result.forecast if data else None
        if forecast is None:
            self._due = None
        elif self._due is None or abs(forecast.due - self._due) >= DUE_STEP:
            self._due = forecast.due  # a forecast wobbling around midnight does not flip the day

    @callback
    def _handle_coordinator_update(self) -> None:
        self._publish()
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> int | None:
        data = self.coordinator.data
        if data is None or data.plant.archived:
            return None
        if data.result.status is PlantStatus.WATER_NOW:
            return 0
        if self._due is None:
            return None
        return max((dt_util.as_local(self._due).date() - dt_util.now().date()).days, 0)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        target = self.coordinator.data.pot.forecast_target if self.coordinator.data else None
        return {"target": target.value if target else None}


class TasksUpcomingSensor(SensorEntity):
    """Forecast waterings in the next days (calibrated pots)."""

    _attr_has_entity_name = True
    _attr_translation_key = "tasks_upcoming"
    _attr_should_poll = False
    _unrecorded_attributes = frozenset({"items"})

    def __init__(self, entry_id: str, manager: SoilMateManager) -> None:
        self._manager = manager
        self._attr_unique_id = f"{entry_id}_tasks_upcoming"
        self._attr_device_info = entry_device_info(entry_id)

    def _items(self) -> list[dict[str, Any]]:
        today = dt_util.now().date()
        horizon = today + timedelta(days=UPCOMING_DAYS)
        items: list[dict[str, Any]] = []
        for plant_id, coordinator in self._manager.coordinators.items():
            data = coordinator.data
            if data is None or data.plant.archived:
                continue
            forecast = data.result.forecast
            day = dt_util.as_local(forecast.due).date() if forecast else None
            if forecast is not None and day is not None and today < day <= horizon:
                items.append(
                    {
                        "plant_id": plant_id,
                        "plant": data.plant.name,
                        "task": data.pot.forecast_target.value
                        if data.pot.forecast_target
                        else "water",
                        "due": day.isoformat(),
                        "confidence": forecast.confidence.value,
                    }
                )
            for item in data.scheduled:
                if today < item.due <= horizon:
                    items.append(
                        {
                            "plant_id": plant_id,
                            "plant": data.plant.name,
                            "task": item.routine.task_type.value,
                            "due": item.due.isoformat(),
                            "confidence": None,
                        }
                    )
        return sorted(items, key=lambda i: (i["due"], i["plant"]))

    @property
    def native_value(self) -> int:
        return len(self._items())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"items": self._items()}

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._manager.async_add_task_listener(self.async_write_ha_state))


class SummarySensor(SensorEntity):
    """What the plants need, in a few sentences (state: when the text last changed).

    The text is built from the computed tasks whenever they change (D-062). An AI rewording is
    shown only while it was written from the current text; otherwise the plain text is shown.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "summary"
    _attr_should_poll = False
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _unrecorded_attributes = frozenset({"text"})

    def __init__(self, entry_id: str, manager: SoilMateManager) -> None:
        self._manager = manager
        self._attr_unique_id = f"{entry_id}_summary"
        self._attr_device_info = entry_device_info(entry_id)
        self._labels: dict[str, str] = {}
        self._text: str | None = None
        self._changed: datetime | None = None

    def _refresh(self) -> None:
        language = self._manager.task_language
        basis = summary_text(summary_lines(self.hass, self._manager, self._labels, language))
        stored = self._manager.store.summary
        text = stored["text"] if stored.get("basis") == basis and stored.get("text") else basis
        if text == self._text:
            return
        self._text = text
        # The time it last changed survives restarts, so a restart is not a "new" summary.
        if text == stored.get("shown") and (
            at := dt_util.parse_datetime(stored.get("shown_at", ""))
        ):
            self._changed = at
        else:
            self._changed = dt_util.utcnow()
            self._manager.async_set_summary_shown(text, self._changed)

    @property
    def native_value(self) -> datetime | None:
        return self._changed

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"text": self._text}

    async def async_added_to_hass(self) -> None:
        self._labels = await async_labels(self.hass, self._manager.task_language)
        self._refresh()

        @callback
        def _changed() -> None:
            self._refresh()
            self.async_write_ha_state()

        self.async_on_remove(self._manager.async_add_task_listener(_changed))
