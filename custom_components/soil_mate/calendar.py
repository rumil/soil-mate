"""Calendar of plant care: forecast waterings over a horizon and today's open tasks."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

from . import SoilMateConfigEntry
from .const import CONF_CALENDAR_DAYS, DEFAULT_CALENDAR_DAYS, DOMAIN
from .core.tasks import Severity, TaskCandidate
from .entity import entry_device_info
from .manager import SoilMateManager
from .texts import task_advice, task_summary

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoilMateConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([PlantCareCalendar(entry, entry.runtime_data.manager)])


class PlantCareCalendar(CalendarEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "plant_care"
    _attr_should_poll = False

    def __init__(self, entry: SoilMateConfigEntry, manager: SoilMateManager) -> None:
        self._entry = entry
        self._manager = manager
        self._attr_unique_id = f"{entry.entry_id}_calendar"
        self._attr_device_info = entry_device_info(entry.entry_id)
        self._labels: dict[str, str] = {}

    async def async_added_to_hass(self) -> None:
        self._labels = await async_get_translations(
            self.hass, self._manager.task_language, "selector", [DOMAIN]
        )
        self.async_on_remove(self._manager.async_add_task_listener(self._async_changed))

    @callback
    def _async_changed(self) -> None:
        self.async_write_ha_state()

    def _label(self, selector: str, option: str) -> str:
        key = f"component.{DOMAIN}.selector.{selector}.options.{option}"
        return self._labels.get(key, option)

    def _events(self) -> list[CalendarEvent]:
        today = dt_util.now().date()
        days = int(self._entry.options.get(CONF_CALENDAR_DAYS, DEFAULT_CALENDAR_DAYS))
        horizon = today + timedelta(days=days)
        events: list[CalendarEvent] = []
        for task in self._manager.visible_tasks(today):
            events.append(
                _all_day(
                    max(task.due, today),
                    task_summary(self._labels, self._manager, task),
                    task_advice(self._labels, task, self._manager) or "",
                    task.key,
                )
            )
        for plant_id, coordinator in self._manager.coordinators.items():
            data = coordinator.data
            forecast = data.result.forecast if data else None
            if data is None or forecast is None or data.plant.archived:
                continue
            day = dt_util.as_local(forecast.due).date()
            if not today < day <= horizon:
                continue  # today's need is already a task
            earliest = dt_util.as_local(forecast.earliest).strftime("%d.%m %H:00")
            latest = dt_util.as_local(forecast.latest).strftime("%d.%m %H:00")
            description = (
                f"{self._label('calendar_text', 'expected')}: {earliest} - {latest}. "
                f"{self._label('calendar_text', 'confidence')}: "
                f"{self._label('calendar_text', forecast.confidence.value)}."
            )
            target = data.pot.forecast_target.value if data.pot.forecast_target else "water"
            events.append(
                _all_day(
                    day,
                    f"{self._label('task_type', target)}: {data.plant.name}",
                    description,
                    f"forecast:{plant_id}",
                )
            )
        for plant_id, coordinator in self._manager.coordinators.items():
            data = coordinator.data
            if data is None or data.plant.archived:
                continue
            for item in data.scheduled:
                if today < item.due <= horizon:
                    candidate = TaskCandidate(
                        key=f"routine:{plant_id}:{item.routine.routine_id}",
                        plant_id=plant_id,
                        task_type=item.routine.task_type,
                        due=item.due,
                        severity=Severity.INFO,
                    )
                    events.append(
                        _all_day(
                            item.due,
                            task_summary(self._labels, self._manager, candidate),
                            "",
                            f"{candidate.key}:{item.due}",
                        )
                    )
        return sorted(events, key=lambda e: (e.start, e.summary))

    @property
    def event(self) -> CalendarEvent | None:
        events = self._events()
        return events[0] if events else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        first, last = dt_util.as_local(start_date).date(), dt_util.as_local(end_date).date()
        return [e for e in self._events() if _day(e.start) <= last and _day(e.end) > first]


def _day(value: date | datetime) -> date:
    return value.date() if isinstance(value, datetime) else value


def _all_day(day: date, summary: str, description: str, uid: str) -> CalendarEvent:
    return CalendarEvent(
        start=day,
        end=day + timedelta(days=1),
        summary=summary,
        description=description or None,
        uid=uid,
    )
