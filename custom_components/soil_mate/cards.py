"""Soil Mate's Lovelace cards: the bundled script and the data it shows (D-078).

The integration serves one script with four cards and adds it to the frontend, so the cards are
in the card picker without a dashboard resource. The cards get their data over a websocket
subscription that sends the whole picture again whenever it changes: plants, tasks to do and what
comes up. Task texts are in the task language (shared by the household, like notifications);
the cards' own words are in the viewer's language. Buttons go through the same handler as
notification buttons.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.translation import async_get_translations
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .core.assignments import Role
from .core.events import EventSource
from .core.status import PlantStatus
from .core.tasks import Severity, TaskCandidate, TaskType
from .texts import task_action, task_advice, task_buttons, task_target, task_why

if TYPE_CHECKING:
    from .coordinator import PlantSnapshot
    from .manager import SoilMateManager

_LOGGER = logging.getLogger(__name__)

URL_PATH: Final = f"/{DOMAIN}/cards"
SCRIPT: Final = "soil-mate-cards.js"
DIRECTORY: Final = Path(__file__).parent / "frontend"
DATA_REGISTERED: Final = f"{DOMAIN}_cards_registered"
SIGNAL_CHANGED: Final = f"{DOMAIN}_cards_changed"
UPCOMING_DAYS: Final = 14  # the upcoming card shows up to this many days (its own setting)

# Colour of a plant's status on the cards.
STATUS_LEVEL: Final = {
    PlantStatus.WATER_NOW: "critical",
    PlantStatus.TOO_WET: "critical",
    PlantStatus.TOO_COLD: "critical",
    PlantStatus.TOO_HOT: "critical",
    PlantStatus.WATER_SOON: "warning",
    PlantStatus.CHECK_SOIL: "warning",
    PlantStatus.AIR_TOO_DRY: "warning",
    PlantStatus.FERTILIZE: "info",
    PlantStatus.OK: "ok",
}


async def async_register_cards(hass: HomeAssistant) -> None:
    """Serve the cards' script and load it in the frontend (once per Home Assistant run)."""
    if hass.data.get(DATA_REGISTERED):
        return
    hass.data[DATA_REGISTERED] = True
    await hass.http.async_register_static_paths(
        [StaticPathConfig(URL_PATH, str(DIRECTORY), cache_headers=False)]
    )
    if "frontend" not in hass.config.components:
        _LOGGER.debug("Frontend not loaded: Soil Mate cards are not added")
        return
    from homeassistant.components.frontend import add_extra_js_url  # noqa: PLC0415

    version = (await async_get_integration(hass, DOMAIN)).version
    add_extra_js_url(hass, f"{URL_PATH}/{SCRIPT}?v={version}")


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_action)


@callback
def async_cards_changed(hass: HomeAssistant) -> None:
    """Something the cards show may have changed: subscriptions rebuild and send if it did."""
    async_dispatcher_send(hass, SIGNAL_CHANGED)


def _manager(hass: HomeAssistant) -> SoilMateManager | None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data.manager if entries else None


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/cards/subscribe",
        vol.Optional("language"): str,
    }
)
@websocket_api.async_response
async def ws_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the cards' data now and again whenever it changes."""
    language = msg.get("language") or hass.config.language
    last: dict[str, Any] | None = None

    async def send() -> None:
        nonlocal last
        data = await async_card_data(hass, language)
        if data != last:
            last = data
            connection.send_message(websocket_api.event_message(msg["id"], data))

    @callback
    def changed() -> None:
        hass.async_create_task(send(), f"{DOMAIN} cards", eager_start=False)

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_CHANGED, changed)
    connection.send_result(msg["id"])
    await send()


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/cards/action",
        vol.Required("key"): str,
        vol.Required("action"): vol.In(["done", "dry", "moist"]),
    }
)
@callback
def ws_action(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A task's button on a card; ``done`` is false when the task was already gone."""
    manager = _manager(hass)
    if manager is None:
        connection.send_error(msg["id"], "not_set_up", "Soil Mate is not set up")
        return
    done = manager.async_task_action(
        msg["key"], msg["action"], connection.user.id, EventSource.CARD
    )
    connection.send_result(msg["id"], {"done": done})


async def _labels(hass: HomeAssistant, language: str) -> dict[str, str]:
    labels: dict[str, str] = {}
    for category in ("selector", "entity"):
        labels |= await async_get_translations(hass, language, category, [DOMAIN])
    return labels


async def async_card_data(hass: HomeAssistant, language: str) -> dict[str, Any]:
    """Everything the four cards show, as plain JSON."""
    ui = await _labels(hass, language)
    prefix = f"component.{DOMAIN}.selector.card_text.options."
    texts = {k.removeprefix(prefix): v for k, v in ui.items() if k.startswith(prefix)}
    manager = _manager(hass)
    if manager is None:
        return {"error": "not_set_up", "texts": texts, "language": language}
    task_labels = manager.labels
    devices = _devices(hass, manager)
    areas = ar.async_get(hass)
    today = dt_util.now().date()

    def area_name(area_id: str | None) -> str | None:
        area = areas.async_get_area(area_id) if area_id else None
        return area.name if area else None

    plants = []
    for plant_id, coordinator in manager.coordinators.items():
        snap = coordinator.data
        if snap is None or snap.plant.archived:
            continue
        device = devices.get(plant_id)
        area_id = device.area_id if device else None
        plants.append(
            _plant(
                hass, manager, snap, ui=ui, device=device, area_id=area_id, area=area_name(area_id)
            )
        )
    tasks = [
        _task(manager, task_labels, task, devices=devices, area_name=area_name)
        for task in manager.visible_tasks(today)
    ]
    return {
        "language": language,
        "task_language": manager.task_language,
        "texts": texts,
        "today": today.isoformat(),
        "plants": plants,
        "tasks": tasks,
        "upcoming": _upcoming(manager, task_labels, devices, area_name, today),
    }


def _devices(hass: HomeAssistant, manager: SoilMateManager) -> dict[str, dr.DeviceEntry]:
    registry = dr.async_get(hass)
    result = {}
    for plant_id in manager.plants():
        device = registry.async_get_device_by_identifier((DOMAIN, plant_id), manager.entry.entry_id)
        if device is not None:
            result[plant_id] = device
    return result


def _plant(
    hass: HomeAssistant,
    manager: SoilMateManager,
    snap: PlantSnapshot,
    *,
    ui: dict[str, str],
    device: dr.DeviceEntry | None,
    area_id: str | None,
    area: str | None,
) -> dict[str, Any]:
    from .coordinator import PlantCoordinator  # noqa: PLC0415 (imports the package)

    plant = snap.plant
    result = snap.result
    status = result.status
    registry = er.async_get(hass)
    roles = PlantCoordinator.air_roles(plant)
    profile = snap.profile
    bars = []
    if entity := roles.get(Role.AIR_TEMPERATURE):
        bars.append(
            {
                "kind": "air_temperature",
                "entity_id": entity,
                "min": profile["temperature_min"],
                "max": profile["temperature_max"],
            }
        )
    if entity := roles.get(Role.AIR_HUMIDITY):
        bars.append(
            {"kind": "air_humidity", "entity_id": entity, "min": profile["air_humidity_min"]}
        )
    forecast = result.forecast
    target = snap.pot.forecast_target.value if snap.pot.forecast_target else "water"
    scheduled = {item.routine.routine_id: item.due for item in snap.scheduled}
    photo = snap.photo
    return {
        "id": plant.plant_id,
        "device_id": device.id if device else None,
        "name": plant.name,
        "species": profile.scientific_name,
        "area_id": area_id,
        "area": area,
        "status": status.value,
        "status_label": ui.get(
            f"component.{DOMAIN}.entity.sensor.status.state.{status.value}", status.value
        ),
        "level": STATUS_LEVEL.get(status, "none"),
        "status_entity": registry.async_get_entity_id("sensor", DOMAIN, f"{plant.plant_id}_status"),
        "has_sensor": Role.SOIL_MOISTURE in plant.sensors,
        "moisture": round(snap.moisture) if snap.moisture is not None else None,
        "threshold": round(result.check_soil_below)
        if result.check_soil_below is not None
        else None,
        "threshold_kind": result.threshold_kind.value if result.threshold_kind else None,
        "next": {
            "kind": "check" if target == TaskType.CHECK_SOIL.value else "water",
            "date": dt_util.as_local(forecast.due).date().isoformat(),
        }
        if forecast is not None
        else None,
        "last_watered": snap.last_watering.at.isoformat() if snap.last_watering else None,
        "next_fertilizing": _iso(scheduled.get("fertilize")),
        "next_repotting": _iso(scheduled.get("repot")),
        "bars": bars,
        "photo": {
            "url": photo.url,
            "author": photo.photo.author,
            "license": photo.photo.license,
            "source": photo.photo.source_url,
        }
        if photo
        else None,
    }


def _iso(day: date | None) -> str | None:
    return day.isoformat() if day else None


def _task(
    manager: SoilMateManager,
    labels: dict[str, str],
    task: TaskCandidate,
    *,
    devices: dict[str, dr.DeviceEntry],
    area_name: Any,
) -> dict[str, Any]:
    members = [m for m, _ in task.members] or [task.plant_id]
    names = manager.plants()
    room_task = bool(task.group and task.members)
    area_ids = sorted({a for m in members if (a := _area(devices, m))})
    return {
        "key": task.key,
        "type": task.task_type.value,
        "reason": task.reasons[0] if task.reasons else None,
        "level": task.severity.name.lower(),
        "due": task.due.isoformat(),
        "action": task_action(labels, manager, task),
        "target": task_target(manager, task),
        "why": task_why(labels, task, manager),
        # Under the action: the room of a plant's task, the plants of a room's task.
        "where": ", ".join(sorted(names[m].name for m in members if m in names))
        if room_task
        else area_name(_area(devices, task.plant_id)),
        "description": task_advice(labels, task, manager),
        "plant_ids": members,
        "device_ids": [devices[m].id for m in members if m in devices],
        "area_ids": area_ids,
        "buttons": task_buttons(labels, task),
    }


def _area(devices: dict[str, dr.DeviceEntry], plant_id: str) -> str | None:
    device = devices.get(plant_id)
    return device.area_id if device else None


def _upcoming(
    manager: SoilMateManager,
    labels: dict[str, str],
    devices: dict[str, dr.DeviceEntry],
    area_name: Any,
    today: date,
) -> list[dict[str, Any]]:
    """Forecast waterings or checks and routines to come, within ``UPCOMING_DAYS``.

    Routines due today are tasks already. A forecast for later today is not a task until the soil
    gets there, so it shows here as long as the plant has no watering or soil-check task.
    """
    horizon = today + timedelta(days=UPCOMING_DAYS)
    soil_tasks = {
        m
        for t in manager.visible_tasks(today)
        if t.task_type in (TaskType.WATER, TaskType.CHECK_SOIL)
        for m in ([m for m, _ in t.members] or [t.plant_id])
    }
    items: list[dict[str, Any]] = []
    for plant_id, coordinator in manager.coordinators.items():
        snap = coordinator.data
        if snap is None or snap.plant.archived:
            continue
        due: list[tuple[date, TaskCandidate]] = []
        forecast = snap.result.forecast
        if forecast is not None:
            target = snap.pot.forecast_target.value if snap.pot.forecast_target else "water"
            day = max(dt_util.as_local(forecast.due).date(), today)
            if not (day == today and plant_id in soil_tasks):
                due.append((day, _future(plant_id, TaskType(target), day, "forecast")))
        for item in snap.scheduled:
            if item.due > today:
                due.append(
                    (item.due, _future(plant_id, item.routine.task_type, item.due, "routine"))
                )
        for day, task in due:
            if day > horizon:
                continue
            area_id = _area(devices, plant_id)
            items.append(
                {
                    "date": day.isoformat(),
                    "type": task.task_type.value,
                    "action": task_action(labels, manager, task),
                    "target": task_target(manager, task),
                    "where": area_name(area_id),
                    "plant_ids": [plant_id],
                    "device_ids": [devices[plant_id].id] if plant_id in devices else [],
                    "area_ids": [area_id] if area_id else [],
                }
            )
    return sorted(items, key=lambda i: (i["date"], i["action"], i["target"]))


def _future(plant_id: str, task_type: TaskType, day: date, kind: str) -> TaskCandidate:
    return TaskCandidate(
        key=f"{kind}:{plant_id}:{task_type.value}:{day}",
        plant_id=plant_id,
        task_type=task_type,
        due=day,
        severity=Severity.INFO,
    )
