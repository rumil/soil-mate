"""Global to-do list: generated care tasks plus the user's own items.

- Checking off a generated task completes that occurrence (and records the care event for
  watering, fertilizing and similar tasks). It never comes back for the same occurrence.
- Deleting a generated task snoozes it until the next day; it returns earlier only if it
  escalates (decision D-008). Items the user adds are ordinary items and are never touched.
"""

from __future__ import annotations

from datetime import date, datetime

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util
from homeassistant.util.ulid import ulid_now

from . import SoilMateConfigEntry
from .const import DOMAIN
from .core.events import EventSource
from .core.tasks import TaskCandidate, TaskType
from .entity import entry_device_info
from .manager import SoilMateManager
from .store import UserItem

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoilMateConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([SoilMateTodo(entry.entry_id, entry.runtime_data.manager)])


class SoilMateTodo(TodoListEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "tasks"
    _attr_should_poll = False
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
        | TodoListEntityFeature.SET_DUE_DATE_ON_ITEM
        | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM
    )

    def __init__(self, entry_id: str, manager: SoilMateManager) -> None:
        self._manager = manager
        self._attr_unique_id = f"{entry_id}_tasks"
        self._attr_device_info = entry_device_info(entry_id)
        self._labels: dict[str, str] = {}

    async def async_added_to_hass(self) -> None:
        self._labels = await async_get_translations(
            self.hass, self._manager.task_language, "selector", [DOMAIN]
        )
        self.async_on_remove(self._manager.async_add_task_listener(self._async_tasks_changed))

    @callback
    def _async_tasks_changed(self) -> None:
        self.async_write_ha_state()

    def _summary(self, task: TaskCandidate) -> str:
        return task_summary(self._labels, self._manager, task)

    def _description(self, task: TaskCandidate) -> str | None:
        return task_advice(self._labels, task, self._manager)

    @property
    def todo_items(self) -> list[TodoItem]:
        generated = [
            TodoItem(
                uid=task.key,
                summary=self._summary(task),
                status=TodoItemStatus.NEEDS_ACTION,
                due=task.due,
                description=self._description(task),
            )
            for task in self._manager.visible_tasks()
        ]
        own = [
            TodoItem(
                uid=item.uid,
                summary=item.summary,
                status=TodoItemStatus(item.status),
                due=_date(item.due),
                description=item.description,
            )
            for item in self._manager.store.user_items
        ]
        return [*generated, *own]

    def _user_item(self, uid: str | None) -> UserItem | None:
        return next((i for i in self._manager.store.user_items if i.uid == uid), None)

    async def async_create_todo_item(self, item: TodoItem) -> None:
        self._manager.store.user_items.append(
            UserItem(
                uid=ulid_now(),
                summary=item.summary or "",
                status=TodoItemStatus(item.status or TodoItemStatus.NEEDS_ACTION).value,
                due=item.due.isoformat() if item.due else None,
                description=item.description,
            )
        )
        self._manager.store.async_schedule_save()
        self.async_write_ha_state()

    async def async_update_todo_item(self, item: TodoItem) -> None:
        if (own := self._user_item(item.uid)) is not None:
            own.summary = item.summary or own.summary
            own.status = TodoItemStatus(item.status or TodoItemStatus.NEEDS_ACTION).value
            own.due = item.due.isoformat() if item.due else None
            own.description = item.description
            self._manager.store.async_schedule_save()
            self.async_write_ha_state()
            return
        if item.uid and item.status is TodoItemStatus.COMPLETED:
            user_id = self._context.user_id if self._context else None
            self._manager.async_complete_task(item.uid, user_id, EventSource.TODO)

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        store = self._manager.store
        own = {i.uid for i in store.user_items}
        if any(uid in own for uid in uids):
            store.user_items = [i for i in store.user_items if i.uid not in uids]
            store.async_schedule_save()
        for uid in uids:
            if uid not in own:
                self._manager.async_dismiss_task(uid)
        self.async_write_ha_state()


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def place_name(hass: HomeAssistant, entity_id: str) -> str:
    """The room of a sensor (its area, or its device's), else the sensor's name."""
    entry = er.async_get(hass).async_get(entity_id)
    area_id = entry.area_id if entry else None
    if entry and not area_id and entry.device_id:
        device = dr.async_get(hass).async_get(entry.device_id)
        area_id = device.area_id if device else None
    if area_id and (area := ar.async_get(hass).async_get_area(area_id)):
        return area.name
    state = hass.states.get(entity_id)
    return str(state.name) if state else entity_id


def task_summary(labels: dict[str, str], manager: SoilMateManager, task: TaskCandidate) -> str:
    """ "Label: plant" in the task language; a custom routine shows its own name; a task shared by
    several plants (dry air in a room) shows the room."""
    if task.group and task.members:
        label = labels.get(
            f"component.{DOMAIN}.selector.task_type.options.{task.task_type.value}",
            task.task_type.value,
        )
        return f"{label}: {place_name(manager.hass, task.group)}"
    plants = manager.plants()
    plant = plants.get(task.plant_id)
    name = plant.name if plant else task.plant_id
    if task.task_type is TaskType.CUSTOM and plant and plant.custom_name:
        return f"{plant.custom_name}: {name}"
    label = labels.get(
        f"component.{DOMAIN}.selector.task_type.options.{task.task_type.value}",
        task.task_type.value,
    )
    return f"{label}: {name}"


def task_advice(
    labels: dict[str, str], task: TaskCandidate, manager: SoilMateManager | None = None
) -> str | None:
    """Short concrete advice for tasks that carry values (soil reading, air, temperature)."""
    if task.reasons and task.reasons[0] == "estimated_check" and len(task.reasons) > 1:
        return labels.get(
            f"component.{DOMAIN}.selector.task_advice.options.estimated_check_{task.reasons[1]}"
        )
    if not task.details or not task.reasons:
        return None
    room = bool(task.group and task.members and manager)
    suffix = "_room" if room else ""
    prefix = f"component.{DOMAIN}.selector.task_advice.options."
    template = None
    if len(task.reasons) > 1:  # e.g. below_threshold + learned/manual
        template = labels.get(f"{prefix}{task.reasons[0]}_{task.reasons[1]}{suffix}")
    template = template or labels.get(f"{prefix}{task.reasons[0]}{suffix}")
    if not template:
        return None
    values = {key: f"{value:.0f}" for key, value in task.details}
    if task.started is not None:
        language = manager.task_language if manager is not None else "en"
        values["since"] = since_text(task.started, language)
    if room and manager is not None and task.reasons[0] in NAMES_ONLY:
        names = manager.plants()
        values["plants"] = ", ".join(
            sorted(names[m].name if m in names else m for m, _ in task.members)
        )
    elif room and manager is not None:
        unit = "%" if task.task_type is TaskType.AIR else " °C"
        names = manager.plants()
        by_limit: dict[float, list[str]] = {}
        for plant_id, limit in task.members:
            name = names[plant_id].name if plant_id in names else plant_id
            by_limit.setdefault(limit, []).append(name)
        order = sorted(by_limit, reverse=task.reasons[0] != "too_hot")
        values["plants"] = "; ".join(
            f"{', '.join(sorted(by_limit[limit]))} ({limit:.0f}{unit})" for limit in order
        )
    try:
        return template.format(**values)
    except KeyError, IndexError, ValueError:
        return None


# Room tasks that list plant names without each plant's limit (D-060).
NAMES_ONLY = frozenset({"spider_mites", "rinse_leaves", "brush_leaves"})


def since_text(moment: datetime, language: str) -> str:
    """A short local time for task texts: "30.11, 11:24" (Polish) or "Nov 30, 11:24"."""
    local = dt_util.as_local(moment)
    if language.split("-", maxsplit=1)[0] == "pl":
        return local.strftime("%d.%m, %H:%M")
    return f"{MONTHS_EN[local.month - 1]} {local.day}, {local:%H:%M}"


MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
