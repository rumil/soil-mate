"""Actions: record, update and delete care events; record checks; get status."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any, cast

import probatio
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .core.events import CareEvent, EventSource, EventType
from .core.fertilizer import FertilizerState
from .core.manual import CheckAnswer
from .core.tasks import TaskCandidate
from .manager import SoilMateManager
from .texts import task_action, task_advice, task_buttons, task_summary, task_target, task_why

ATTR_PLANT = "plant"
ATTR_EVENT_TYPE = "event_type"
ATTR_EVENT_ID = "event_id"
ATTR_AT = "at"
ATTR_NOTE = "note"

RECORD_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_PLANT): cv.string,
        probatio.Required(ATTR_EVENT_TYPE): probatio.In([t.value for t in EventType]),
        probatio.Optional(ATTR_AT): cv.datetime,
        probatio.Optional(ATTR_NOTE): cv.string,
    }
)
UPDATE_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_EVENT_ID): cv.string,
        probatio.Optional(ATTR_EVENT_TYPE): probatio.In([t.value for t in EventType]),
        probatio.Optional(ATTR_AT): cv.datetime,
        probatio.Optional(ATTR_NOTE): cv.string,
    }
)
DELETE_SCHEMA = probatio.Schema({probatio.Required(ATTR_EVENT_ID): cv.string})
STATUS_SCHEMA = probatio.Schema({probatio.Optional(ATTR_PLANT): cv.string})
ATTR_RESULT = "result"
ATTR_TASK = "task"
ATTR_BUTTON = "button"
ATTR_TASK_KEY = "task_key"
ATTR_TASK_TYPE = "task_type"
PRESS_SCHEMA = probatio.All(
    probatio.Schema(
        {
            probatio.Optional(ATTR_PLANT): cv.string,
            probatio.Optional(ATTR_TASK, default=1): probatio.All(
                probatio.Coerce(int), probatio.Range(min=1, max=20)
            ),
            probatio.Optional(ATTR_BUTTON, default=1): probatio.All(
                probatio.Coerce(int), probatio.Range(min=1, max=3)
            ),
            probatio.Optional(ATTR_TASK_KEY): cv.string,
            probatio.Optional(ATTR_TASK_TYPE): cv.string,
        }
    ),
    cv.has_at_least_one_key(ATTR_PLANT, ATTR_TASK_KEY),
)
CHECK_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_PLANT): cv.string,
        probatio.Required(ATTR_RESULT): probatio.In(["dry", "moist"]),
    }
)


def _manager(hass: HomeAssistant) -> SoilMateManager:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data.manager  # type: ignore[no-any-return]
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=dt_util.get_default_time_zone())


def _event(e: CareEvent) -> dict[str, Any]:
    return e.as_dict()


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    async def record_event(call: ServiceCall) -> ServiceResponse:
        manager = _manager(hass)
        plant_id = manager.plant_id_from_device(call.data[ATTR_PLANT])
        stored = manager.async_record_event(
            plant_id,
            EventType(call.data[ATTR_EVENT_TYPE]),
            source=EventSource.SERVICE,
            at=_aware(call.data.get(ATTR_AT)),
            user_id=call.context.user_id,
            note=call.data.get(ATTR_NOTE),
        )
        return {"event": _event(stored)}

    async def update_event(call: ServiceCall) -> ServiceResponse:
        event_type = call.data.get(ATTR_EVENT_TYPE)
        changed = _manager(hass).async_update_event(
            call.data[ATTR_EVENT_ID],
            at=_aware(call.data.get(ATTR_AT)),
            note=call.data.get(ATTR_NOTE),
            event_type=EventType(event_type) if event_type else None,
        )
        return {"event": _event(changed)}

    async def delete_event(call: ServiceCall) -> None:
        _manager(hass).async_delete_event(call.data[ATTR_EVENT_ID])

    async def get_status(call: ServiceCall) -> ServiceResponse:
        manager = _manager(hass)
        only = (
            manager.plant_id_from_device(call.data[ATTR_PLANT])
            if call.data.get(ATTR_PLANT)
            else None
        )
        tasks = manager.visible_tasks()
        plants = []
        for plant_id, coordinator in manager.coordinators.items():
            if only and plant_id != only:
                continue
            snap = coordinator.data
            plants.append(
                {
                    "plant_id": plant_id,
                    "name": snap.plant.name,
                    "species": snap.profile.scientific_name,
                    "archived": snap.plant.archived,
                    "status": snap.result.status.value,
                    "reasons": list(snap.result.reasons),
                    "soil_moisture": snap.moisture,
                    "no_data_since": _iso(snap.no_data_since),
                    "photo": {
                        "url": snap.photo.url,
                        "source": snap.photo.photo.source,
                    }
                    if snap.photo
                    else None,
                    "check_soil_below": snap.result.check_soil_below,
                    "last_watered": snap.last_watering.at.isoformat()
                    if snap.last_watering
                    else None,
                    "last_fertilized": snap.last_fertilizing.at.isoformat()
                    if snap.last_fertilizing
                    else None,
                    "fertilizer": fertilizer_info(snap.fertilizer),
                    "tasks": [
                        {
                            "key": t.key,
                            "type": t.task_type.value,
                            "due": t.due.isoformat(),
                            "severity": t.severity.name.lower(),
                        }
                        for t in tasks
                        if t.plant_id == plant_id
                    ],
                }
            )
        shown = [t for t in tasks if only is None or t.plant_id == only]
        return cast(
            ServiceResponse,
            {
                "checked_at": dt_util.now().isoformat(),
                "plants": plants,
                "tasks": [task_details(manager, t) for t in shown],
            },
        )

    hass.services.async_register(
        DOMAIN, "record_event", record_event, RECORD_SCHEMA, SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, "update_event", update_event, UPDATE_SCHEMA, SupportsResponse.OPTIONAL
    )
    hass.services.async_register(DOMAIN, "delete_event", delete_event, DELETE_SCHEMA)
    hass.services.async_register(
        DOMAIN, "get_status", get_status, STATUS_SCHEMA, SupportsResponse.ONLY
    )

    async def record_check(call: ServiceCall) -> None:
        manager = _manager(hass)
        plant_id = manager.plant_id_from_device(call.data[ATTR_PLANT])
        manager.async_record_check(
            plant_id,
            CheckAnswer(call.data[ATTR_RESULT]),
            source=EventSource.SERVICE,
            user_id=call.context.user_id,
        )

    hass.services.async_register(DOMAIN, "record_check", record_check, CHECK_SCHEMA)

    async def press_task_button(call: ServiceCall) -> ServiceResponse:
        """A task's button from any dashboard or script (D-096): the plant's n-th open task
        (as in the ``needs_attention`` attributes) or a task key, and its first or second
        button. Recorded with the user who pressed it."""
        manager = _manager(hass)
        task = _pressed_task(manager, call.data)
        buttons = task_buttons(manager.labels, task)
        if call.data[ATTR_BUTTON] > len(buttons):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_button")
        button = buttons[call.data[ATTR_BUTTON] - 1]
        if not manager.async_task_action(
            task.key, button["action"], call.context.user_id, EventSource.SERVICE
        ):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_task")
        return {
            "task": task_action(manager.labels, manager, task),
            "plant": task_target(manager, task),
            "button": button["label"],
        }

    hass.services.async_register(
        DOMAIN, "press_task_button", press_task_button, PRESS_SCHEMA, SupportsResponse.OPTIONAL
    )

    async def generate_summary(call: ServiceCall) -> ServiceResponse:
        from .ai import async_generate_summary  # noqa: PLC0415

        return cast(ServiceResponse, await async_generate_summary(hass, _manager(hass)))

    async def generate_profile(call: ServiceCall) -> ServiceResponse:
        from .ai import async_generate_profile  # noqa: PLC0415

        manager = _manager(hass)
        plant_id = manager.plant_id_from_device(call.data[ATTR_PLANT])
        return cast(ServiceResponse, await async_generate_profile(hass, manager, plant_id))

    hass.services.async_register(
        DOMAIN, "generate_summary", generate_summary, probatio.Schema({}), SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN,
        "generate_profile",
        generate_profile,
        probatio.Schema({probatio.Required(ATTR_PLANT): cv.string}),
        SupportsResponse.OPTIONAL,
    )


def _pressed_task(manager: SoilMateManager, data: Mapping[str, Any]) -> TaskCandidate:
    tasks = manager.visible_tasks()
    if key := data.get(ATTR_TASK_KEY):
        found = next((t for t in tasks if t.key == key), None)
    else:
        plant_id = manager.plant_id_from_device(data[ATTR_PLANT])
        own = [t for t in tasks if t.plant_id == plant_id]
        found = own[data[ATTR_TASK] - 1] if data[ATTR_TASK] <= len(own) else None
    if found is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_task")
    # The task on the dashboard may have changed since it was drawn: refuse a different one.
    if (expected := data.get(ATTR_TASK_TYPE)) and found.task_type.value != expected:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="task_changed",
            translation_placeholders={"task": task_action(manager.labels, manager, found)},
        )
    return found


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def fertilizer_info(state: FertilizerState | None) -> dict[str, Any] | None:
    """The estimated fertilizer level (D-093), or None when fertilizing is off."""
    if state is None:
        return None
    return {
        "level": state.level.value,
        "share": state.fraction,
        "days_left": state.days_left,
        "resting": state.resting,
        "ec": state.ec.value,
        "ec_change": state.ec_change,
    }


def task_details(manager: SoilMateManager, task: TaskCandidate) -> dict[str, Any]:
    """A task as automations need it: texts in the task language and ready push buttons (D-063).

    ``actions`` are the buttons for a mobile app notification, named by their effect like on the
    cards (D-078); Soil Mate handles them and records who tapped.
    """
    labels = manager.labels
    names = manager.plants()
    members = [task.plant_id]
    summary = task_summary(labels, manager, task)
    target = task_target(manager, task)
    kinds = {"done": "DONE", "fed": "FED", "dry": "DRY", "moist": "MOIST"}
    actions = [
        {
            "action": f"SOIL_MATE_{kinds[button['action']]}::{task.key}",
            "title": f"{button['label']}: {target}",
        }
        for button in task_buttons(labels, task)
    ]
    return {
        "key": task.key,
        "summary": summary,
        "action": task_action(labels, manager, task),
        "target": target,
        "why": task_why(labels, task, manager),
        "description": task_advice(labels, task, manager),
        "type": task.task_type.value,
        "severity": task.severity.name.lower(),
        "due": task.due.isoformat(),
        "since": task.started.isoformat() if task.started else None,
        "plant_ids": members,
        "device_ids": manager.device_ids(members),
        "plants": [names[m].name for m in members if m in names],
        "actions": actions,
    }
