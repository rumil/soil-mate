"""The Soil Mate integration."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_change, async_track_time_interval
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .cards import async_cards_changed, async_register_cards, async_setup_websocket
from .const import (
    CONF_AI_TASK,
    CONF_ANOMALIES,
    CONF_AREA_ID,
    CONF_SENSORS,
    CONF_SUMMARY_AI,
    CONF_SUMMARY_TIME,
    DOMAIN,
    PHOTO_RETRY,
)
from .coordinator import PlantCoordinator
from .core.anomalies import AnomalyType
from .core.events import EventSource
from .entity import area_name, plant_device_info
from .issues import async_check_issues
from .knowledge.library import Library
from .manager import SoilMateManager
from .services import async_setup_services
from .store import KnowledgeCache, SoilMateStore

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.EVENT,
    Platform.IMAGE,
    Platform.SENSOR,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


@dataclass
class SoilMateData:
    manager: SoilMateManager


type SoilMateConfigEntry = ConfigEntry[SoilMateData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register services and the cards' websocket commands once (they find the entry per call)."""
    async_setup_services(hass)
    async_setup_websocket(hass)
    return True


# Options and sensor roles of features removed in 0.8 (D-072 to D-074).
REMOVED_OPTIONS = frozenset({"stale_hours", "check_unassigned_sensors", "battery_low"})
REMOVED_ROLES = frozenset({"battery"})


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """1.2: drop options and sensor roles of removed features (D-075); 1.3: the to-do list (D-081);
    1.4: the plant's area (D-091)."""
    if entry.version > 1:
        return False  # downgrade from a future version
    if entry.minor_version < 2:
        options = {k: v for k, v in entry.options.items() if k not in REMOVED_OPTIONS}
        if CONF_ANOMALIES in options:
            known = {t.value for t in AnomalyType}
            options[CONF_ANOMALIES] = [k for k in options[CONF_ANOMALIES] if k in known]
        for subentry in list(entry.subentries.values()):
            sensors = dict(subentry.data.get(CONF_SENSORS) or {})
            if REMOVED_ROLES & sensors.keys():
                kept = {k: v for k, v in sensors.items() if k not in REMOVED_ROLES}
                hass.config_entries.async_update_subentry(
                    entry, subentry, data={**subentry.data, CONF_SENSORS: kept}
                )
        hass.config_entries.async_update_entry(entry, options=options, minor_version=2)
        _LOGGER.debug("Migrated Soil Mate entry to 1.2")
    if entry.minor_version < 3:
        registry = er.async_get(hass)
        if todo_id := registry.async_get_entity_id("todo", DOMAIN, f"{entry.entry_id}_tasks"):
            registry.async_remove(todo_id)
        hass.config_entries.async_update_entry(entry, minor_version=3)
        _LOGGER.debug("Migrated Soil Mate entry to 1.3")
    if entry.minor_version < 4:
        # The device keeps the area it has; the user changes it in Home Assistant (D-091).
        for subentry in list(entry.subentries.values()):
            if CONF_AREA_ID in subentry.data:
                data = {k: v for k, v in subentry.data.items() if k != CONF_AREA_ID}
                hass.config_entries.async_update_subentry(entry, subentry, data=data)
        hass.config_entries.async_update_entry(entry, minor_version=4)
        _LOGGER.debug("Migrated Soil Mate entry to 1.4")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SoilMateConfigEntry) -> bool:
    """Load stored data, sync sensor assignments and start one coordinator per plant."""
    store = SoilMateStore(hass, entry.entry_id)
    knowledge = KnowledgeCache(hass, entry.entry_id)
    await store.async_load()
    await knowledge.async_load()
    library = await hass.async_add_executor_job(Library.load)
    manager = SoilMateManager(hass, entry, store, knowledge, library)
    await manager.async_load_labels()  # texts for anomaly notifications fired at startup
    await manager.photos.async_load()
    manager.async_sync_plants(dt_util.utcnow())

    # Devices exist before their entities (one naming scheme for all of a plant's entities, D-044)
    # and before the first refresh, whose events carry the plants' device ids.
    _async_sync_devices(hass, entry, manager)
    for plant_id in manager.plants():
        coordinator = PlantCoordinator(hass, manager, plant_id)
        await coordinator.async_config_entry_first_refresh()
        entry.async_on_unload(coordinator.async_add_listener(manager.async_coordinator_updated))
        manager.coordinators[plant_id] = coordinator

    entry.runtime_data = SoilMateData(manager)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    manager.async_coordinator_updated()  # announce tasks already due at startup (once each)
    from . import llm_api  # noqa: PLC0415 (platform-style module; avoids an import cycle)

    entry.async_on_unload(llm_api.async_register(hass))
    _async_schedule_summary(hass, entry)
    entry.async_on_unload(
        hass.bus.async_listen(NOTIFICATION_ACTION, partial(_async_notification_action, manager))
    )
    async_check_issues(hass, manager)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    _async_start_photos(hass, entry, manager)
    await async_register_cards(hass)
    entry.async_on_unload(manager.async_add_task_listener(lambda: async_cards_changed(hass)))
    async_cards_changed(hass)
    return True


def _async_start_photos(
    hass: HomeAssistant, entry: SoilMateConfigEntry, manager: SoilMateManager
) -> None:
    """Look up missing species photos now (in the background) and again every few hours."""

    @callback
    def fetch(*_: Any) -> None:
        if manager.photo_names():
            entry.async_create_background_task(
                hass, manager.async_fetch_photos(), f"{DOMAIN} photos", eager_start=False
            )

    fetch()
    entry.async_on_unload(async_track_time_interval(hass, fetch, PHOTO_RETRY))


NOTIFICATION_ACTION = "mobile_app_notification_action"
ACTION_PREFIX = "SOIL_MATE_"


@callback
def _async_notification_action(manager: SoilMateManager, event: Event[dict[str, Any]]) -> None:
    """Buttons in notifications: SOIL_MATE_DONE / _DRY / _MOIST followed by "::<task key>".

    Handled here rather than in an automation so the care event keeps the user who tapped.
    """
    action = str(event.data.get("action", ""))
    if not action.startswith(ACTION_PREFIX) or "::" not in action:
        return
    kind, key = action.removeprefix(ACTION_PREFIX).split("::", 1)
    # A task already done or no longer needed is ignored.
    manager.async_task_action(key, kind.lower(), event.context.user_id, EventSource.NOTIFICATION)


def _async_schedule_summary(hass: HomeAssistant, entry: SoilMateConfigEntry) -> None:
    """Reword the summary with AI daily at the configured time (when chosen, D-062)."""
    when = entry.options.get(CONF_SUMMARY_TIME)
    options = entry.options
    if not when or not options.get(CONF_AI_TASK) or not options.get(CONF_SUMMARY_AI):
        return
    hour, minute, *_ = (int(part) for part in str(when).split(":"))

    async def _run(now: datetime) -> None:
        from .ai import async_generate_summary  # noqa: PLC0415

        try:
            await async_generate_summary(hass, entry.runtime_data.manager)
        except HomeAssistantError as err:
            _LOGGER.warning("Daily plant summary failed: %s", err)

    entry.async_on_unload(async_track_time_change(hass, _run, hour=hour, minute=minute, second=0))


def _async_sync_devices(
    hass: HomeAssistant, entry: SoilMateConfigEntry, manager: SoilMateManager
) -> None:
    """Create plant devices and apply the archive state (D-009). A new plant's device gets the
    area chosen when adding it; after that the area is the user's (D-091, D-097)."""
    registry = dr.async_get(hass)
    for plant_id, plant in manager.plants().items():
        device = registry.async_get_device_by_identifier((DOMAIN, plant_id), entry.entry_id)
        if device is None:
            info = plant_device_info(
                plant_id,
                plant.name,
                manager.profile(plant).scientific_name,
                area_name(hass, plant.device_area),
            )
            device = registry.async_get_or_create(
                config_entry_id=entry.entry_id, config_subentry_id=plant_id, **info
            )
        changes: dict[str, object] = {}
        if plant.archived and device.disabled_by is None:
            changes["disabled_by"] = dr.DeviceEntryDisabler.INTEGRATION
        elif not plant.archived and device.disabled_by is dr.DeviceEntryDisabler.INTEGRATION:
            changes["disabled_by"] = None
        if changes:
            registry.async_update_device(device.id, **changes)  # type: ignore[arg-type]


async def _async_update_listener(hass: HomeAssistant, entry: SoilMateConfigEntry) -> None:
    """Plants were added, changed or removed: reload."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SoilMateConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        manager = entry.runtime_data.manager
        await manager.store.async_save()
        await manager.knowledge.async_save()
        async_cards_changed(hass)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: SoilMateConfigEntry) -> None:
    """The integration was deleted: remove its stored data."""
    await SoilMateStore(hass, entry.entry_id).async_remove()
    await KnowledgeCache(hass, entry.entry_id).async_remove()
