"""Runtime state shared by all platforms: plants, events, tasks and knowledge."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util
from homeassistant.util.ulid import ulid_now

from .const import (
    ANNOUNCE_RETENTION_DAYS,
    CONF_AIR_WARNINGS,
    CONF_ANOMALY_WARNINGS,
    CONF_ARCHIVED,
    CONF_CLEAN_DAYS,
    CONF_CUSTOM_DAYS,
    CONF_CUSTOM_NAME,
    CONF_DEVICE_AREA,
    CONF_EXTERNAL_ACCEPTED,
    CONF_FERTILIZING_DAYS,
    CONF_FERTILIZING_MODE,
    CONF_GBIF_KEY,
    CONF_HUMIDIFIER,
    CONF_MANUAL_THRESHOLD,
    CONF_OPB_CLIENT_ID,
    CONF_OPB_CLIENT_SECRET,
    CONF_OVERRIDES,
    CONF_PAUSE_IN_REST,
    CONF_PHOTO,
    CONF_PHOTOS,
    CONF_POT_DIAMETER,
    CONF_POT_HEIGHT,
    CONF_POT_LIGHT,
    CONF_POT_MATERIAL,
    CONF_POT_SUBSTRATE,
    CONF_REPOT_MONTHS,
    CONF_ROTATE_DAYS,
    CONF_SAFETY_FLOOR,
    CONF_SCIENTIFIC_NAME,
    CONF_SENSORS,
    CONF_SPECIES_ID,
    CONF_TASK_LANGUAGE,
    DOMAIN,
    EVENT_ANOMALY,
    EVENT_RECORDED,
    EVENT_TASK_DUE,
    LANGUAGE_SYSTEM,
    SUBENTRY_PLANT,
)
from .core import assignments as assign
from .core import events as ev
from .core import tasks as tk
from .core.anomalies import Anomaly
from .core.fertilizer import WITH_FERTILIZER
from .core.manual import Check, CheckAnswer, Pot
from .core.profile import CareProfile
from .core.status import room_states_per_plant, soil_answers
from .knowledge.library import Library
from .knowledge.openplantbook import OpenPlantbookClient
from .knowledge.resolver import plant_profile
from .photos import PlantPhotos, StoredPhoto
from .store import KnowledgeCache, SoilMateStore

type CareEventSeed = tuple[str, datetime]  # (event id, time) of a detected watering

if TYPE_CHECKING:
    from . import SoilMateConfigEntry
    from .coordinator import PlantCoordinator

_LOGGER = logging.getLogger(__name__)

# Completing these generated tasks records a care event.
TASK_EVENTS: Mapping[tk.TaskType, ev.EventType] = {
    tk.TaskType.WATER: ev.EventType.WATERING,
    tk.TaskType.FERTILIZE: ev.EventType.FERTILIZING,
    tk.TaskType.MIST: ev.EventType.MISTING,
    tk.TaskType.CLEAN: ev.EventType.CLEANING,
    tk.TaskType.REPOT: ev.EventType.REPOTTING,
    tk.TaskType.PRUNE: ev.EventType.PRUNING,
    tk.TaskType.ROTATE: ev.EventType.ROTATING,
}


@dataclass(frozen=True, slots=True)
class PlantConfig:
    """A plant subentry in typed form."""

    plant_id: str
    name: str
    species_id: str | None
    scientific_name: str | None
    sensors: Mapping[assign.Role, str]
    archived: bool
    overrides: Mapping[str, Any]
    manual_threshold: float | None
    external_accepted: bool
    safety_floor: float | None = None
    fertilizing_mode: str = "liquid"
    fertilizing_days: int | None = None  # None: from the species profile
    repot_months: int | None = None  # None: from the species profile, 0: off
    rotate_days: int = 0
    clean_days: int = 0
    custom_name: str | None = None
    custom_days: int = 0
    pause_in_rest: bool = False
    air_warnings: bool = True
    anomaly_warnings: bool = True
    humidifier: bool = False
    photo: bool = True
    gbif_key: int | None = None
    pot: Pot = field(default_factory=Pot)
    device_area: str | None = None  # only for creating the device (D-097)

    @classmethod
    def from_subentry(cls, subentry: ConfigSubentry) -> PlantConfig:
        data = subentry.data
        # Roles no longer used (e.g. the battery, D-073) are ignored until the migration drops them.
        raw = (data.get(CONF_SENSORS) or {}).items()
        sensors = {assign.Role(k): v for k, v in raw if v and k in assign.Role}
        return cls(
            plant_id=subentry.subentry_id,
            name=subentry.title,
            species_id=data.get(CONF_SPECIES_ID),
            scientific_name=data.get(CONF_SCIENTIFIC_NAME),
            sensors=sensors,
            device_area=data.get(CONF_DEVICE_AREA) or None,
            archived=bool(data.get(CONF_ARCHIVED, False)),
            overrides=dict(data.get(CONF_OVERRIDES) or {}),
            manual_threshold=data.get(CONF_MANUAL_THRESHOLD),
            external_accepted=bool(data.get(CONF_EXTERNAL_ACCEPTED, False)),
            safety_floor=data.get(CONF_SAFETY_FLOOR),
            fertilizing_mode=str(data.get(CONF_FERTILIZING_MODE) or "liquid"),
            fertilizing_days=_int_or_none(data.get(CONF_FERTILIZING_DAYS)),
            repot_months=_int_or_none(data.get(CONF_REPOT_MONTHS)),
            rotate_days=int(data.get(CONF_ROTATE_DAYS) or 0),
            clean_days=int(data.get(CONF_CLEAN_DAYS) or 0),
            custom_name=(data.get(CONF_CUSTOM_NAME) or None),
            custom_days=int(data.get(CONF_CUSTOM_DAYS) or 0),
            pause_in_rest=bool(data.get(CONF_PAUSE_IN_REST, False)),
            air_warnings=bool(data.get(CONF_AIR_WARNINGS, True)),
            anomaly_warnings=bool(data.get(CONF_ANOMALY_WARNINGS, True)),
            humidifier=bool(data.get(CONF_HUMIDIFIER, False)),
            photo=bool(data.get(CONF_PHOTO, True)),
            gbif_key=_int_or_none(data.get(CONF_GBIF_KEY)),
            pot=Pot(
                diameter_cm=_float_or_none(data.get(CONF_POT_DIAMETER)),
                height_cm=_float_or_none(data.get(CONF_POT_HEIGHT)),
                material=data.get(CONF_POT_MATERIAL) or None,
                substrate=data.get(CONF_POT_SUBSTRATE) or None,
                light=data.get(CONF_POT_LIGHT) or None,
            ),
        )


def _float_or_none(value: Any) -> float | None:
    return None if value in (None, "") else float(value)


def _int_or_none(value: Any) -> int | None:
    return None if value in (None, "") else int(value)


class SoilMateManager:
    """Owns the store and the plant coordinators of one config entry."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SoilMateConfigEntry,
        store: SoilMateStore,
        knowledge: KnowledgeCache,
        library: Library,
    ) -> None:
        self.hass = hass
        self.entry = entry
        self.store = store
        self.knowledge = knowledge
        self.library = library
        self.coordinators: dict[str, PlantCoordinator] = {}
        self.photos = PlantPhotos(hass, knowledge)
        self._opb: OpenPlantbookClient | None = None
        self._task_listeners: list[Callable[[], None]] = []
        self.labels: dict[str, str] = {}  # selector texts in the task language (notifications)

    # ----- plants -------------------------------------------------------------------------

    def plants(self) -> dict[str, PlantConfig]:
        return {
            s.subentry_id: PlantConfig.from_subentry(s)
            for s in self.entry.get_subentries_of_type(SUBENTRY_PLANT)
        }

    def plant(self, plant_id: str) -> PlantConfig:
        subentry = self.entry.subentries.get(plant_id)
        if subentry is None or subentry.subentry_type != SUBENTRY_PLANT:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_plant")
        return PlantConfig.from_subentry(subentry)

    def profile(self, plant: PlantConfig) -> CareProfile:
        external = None
        generated = None
        if plant.species_id is None and plant.scientific_name:
            cached = self.knowledge.get(plant.scientific_name.casefold())
            external = cached.get("openplantbook") if cached else None
            generated = cached.get("ai", {}).get("values") if cached else None
        return plant_profile(
            self.library,
            species_id=plant.species_id,
            scientific_name=plant.scientific_name,
            overrides=plant.overrides,
            external=external,
            external_accepted=plant.external_accepted,
            generated=generated,
        )

    def gbif_key(self, plant: PlantConfig) -> int | None:
        """The plant's GBIF key: chosen in the flow, else the library species'."""
        if plant.gbif_key:
            return plant.gbif_key
        entry = self.library.get(plant.species_id) if plant.species_id else None
        return entry.gbif_key if entry else None

    def opb_client(self) -> OpenPlantbookClient | None:
        """OpenPlantbook, when the user has set it up (the options flow reloads the entry)."""
        client_id = self.entry.options.get(CONF_OPB_CLIENT_ID)
        secret = self.entry.options.get(CONF_OPB_CLIENT_SECRET)
        if not client_id or not secret:
            return None
        if self._opb is None:
            self._opb = OpenPlantbookClient(async_get_clientsession(self.hass), client_id, secret)
        return self._opb

    def photo_name(self, plant: PlantConfig) -> str | None:
        """The scientific name the plant's photo is looked up by."""
        if plant.scientific_name:
            return plant.scientific_name
        entry = self.library.get(plant.species_id) if plant.species_id else None
        return entry.scientific_name if entry else None

    def photos_enabled(self, plant: PlantConfig) -> bool:
        """Photos come only from OpenPlantbook, so they need its credentials (D-089)."""
        return (
            bool(self.entry.options.get(CONF_PHOTOS, True))
            and bool(self.entry.options.get(CONF_OPB_CLIENT_ID))
            and bool(self.entry.options.get(CONF_OPB_CLIENT_SECRET))
            and plant.photo
            and not plant.archived
        )

    def plant_photo(self, plant: PlantConfig) -> StoredPhoto | None:
        """The species photo shown for this plant, if photos are on and one is cached."""
        name = self.photo_name(plant)
        return self.photos.get(name) if name and self.photos_enabled(plant) else None

    def photo_names(self) -> dict[str, dict[str, Any] | None]:
        """Species whose photo is wanted by at least one plant, with the OpenPlantbook record
        already cached for them (species outside the library)."""
        wanted: dict[str, dict[str, Any] | None] = {}
        for plant in self.plants().values():
            if self.photos_enabled(plant) and (name := self.photo_name(plant)):
                cached = self.knowledge.get(name.casefold()) or {}
                wanted[name] = cached.get("openplantbook")
        return wanted

    def photo_synonyms(self, names: Iterable[str]) -> dict[str, tuple[str, ...]]:
        """Earlier scientific names of library species, also searched for a photo."""
        return {
            name: entry.synonyms
            for name in names
            if (entry := self.library.by_scientific_name(name)) and entry.synonyms
        }

    async def async_fetch_photos(self) -> None:
        """Look up missing photos; plants of species that got one are shown again."""
        client = self.opb_client()
        if client is None:
            return
        wanted = self.photo_names()
        found = await self.photos.async_fetch(client, wanted, self.photo_synonyms(wanted))
        for plant_id, coordinator in self.coordinators.items():
            if found and self.photo_name(self.plant(plant_id)) in found:
                coordinator.async_recompute()

    def device_ids(self, plant_ids: list[str]) -> list[str]:
        """The plants' device ids (for automations filtering by device, D-082)."""
        registry = dr.async_get(self.hass)
        found = (
            registry.async_get_device_by_identifier((DOMAIN, p), self.entry.entry_id)
            for p in plant_ids
        )
        return [device.id for device in found if device is not None]

    def plant_id_from_device(self, device_id: str) -> str:
        """The plant of a device id, or of any entity id on the plant's device (D-096)."""
        if "." in device_id and (entry := er.async_get(self.hass).async_get(device_id)):
            device_id = entry.device_id or ""
        device = dr.async_get(self.hass).async_get(device_id)
        if device is not None:
            for domain, identifier in device.identifiers:
                if domain == DOMAIN and identifier in self.entry.subentries:
                    return identifier
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_plant")

    @callback
    def async_sync_plants(self, now: datetime) -> None:
        """Align stored assignments with the subentries and forget removed plants."""
        plants = self.plants()
        history = list(self.store.assignments)
        for plant_id, plant in plants.items():
            wanted: dict[assign.Role, str | None] = {role: None for role in assign.Role}
            if not plant.archived:
                wanted |= dict(plant.sensors)
            history, _ = assign.apply(history, plant_id, wanted, now)
        for plant_id in {a.plant_id for a in history} - set(plants):
            history = assign.close_all(history, plant_id, now)
        removed = set(self.store.plants) - set(plants)
        for plant_id in removed:
            del self.store.plants[plant_id]
        if history != self.store.assignments or removed:
            self.store.assignments = history
            self.store.async_schedule_save()
        self._async_split_room_tasks()

    @callback
    def _async_split_room_tasks(self) -> None:
        """Room tasks of 0.8 and older: their done state goes to each plant's own task (D-084)."""
        if not any(k.startswith("room:") for r in self.store.plants.values() for k in r.tasks):
            return
        plants = self.plants()
        sensors = {
            plant_id: sensor
            for plant_id, plant in plants.items()
            if (sensor := plant.sensors.get(assign.Role.AIR_HUMIDITY))
        }
        records = {plant_id: self.store.plant(plant_id) for plant_id in plants}
        split = room_states_per_plant(
            {plant_id: r.tasks for plant_id, r in records.items()},
            sensors,
            dt_util.get_default_time_zone(),
        )
        for plant_id, states in split.items():
            records[plant_id].tasks = states
        self.store.async_schedule_save()

    def soil_segments(
        self, plant_id: str, since: datetime, role: assign.Role = assign.Role.SOIL_MOISTURE
    ) -> tuple[list[tuple[str, datetime, datetime | None]], list[datetime]]:
        """Soil sensor periods of a plant, and the sensor changes that reset calibration.

        History before the first assignment belongs to the plant (bootstrap), unless the sensor
        served another plant then; later sensor changes reset the wet anchor (brief 6.1). The
        same periods serve the soil conductivity (``role``, D-093).
        """
        history = self.store.assignments
        own = sorted(
            (a for a in history if a.plant_id == plant_id and a.role is role),
            key=lambda a: a.start,
        )
        segments: list[tuple[str, datetime, datetime | None]] = []
        for n, item in enumerate(own):
            start = item.start
            if n == 0:
                ends = [
                    b.end
                    for b in history
                    if b.entity_id == item.entity_id
                    and b.role is role
                    and b.plant_id != plant_id
                    and b.end is not None
                    and b.end <= item.start
                ]
                start = max([since, *ends])
            if item.end is None or item.end > since:
                segments.append((item.entity_id, max(start, since), item.end))
        return segments, [a.start for a in own[1:]]

    # ----- events -------------------------------------------------------------------------

    @callback
    def async_record_event(
        self,
        plant_id: str,
        event_type: ev.EventType,
        *,
        source: ev.EventSource,
        at: datetime | None = None,
        user_id: str | None = None,
        note: str | None = None,
    ) -> ev.CareEvent:
        self.plant(plant_id)
        when = at or dt_util.utcnow()
        if when > dt_util.utcnow():
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="event_in_future"
            )
        record = self.store.plant(plant_id)
        new = ev.CareEvent(ulid_now(), event_type, when, source, user_id, note)
        record.events, stored = ev.record(record.events, new)
        self.store.async_schedule_save()
        self.hass.bus.async_fire(
            EVENT_RECORDED,
            {
                "plant_id": plant_id,
                "event_id": stored.event_id,
                "event_type": stored.event_type.value,
                "user_id": user_id,
            },
        )
        self._async_plant_changed(plant_id)
        return stored

    def _find_event(self, event_id: str) -> tuple[str, list[ev.CareEvent]]:
        for plant_id, record in self.store.plants.items():
            if any(e.event_id == event_id for e in record.events):
                return plant_id, record.events
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_event")

    @callback
    def async_update_event(
        self,
        event_id: str,
        *,
        at: datetime | None,
        note: str | None,
        event_type: ev.EventType | None,
    ) -> ev.CareEvent:
        plant_id, events = self._find_event(event_id)
        if at and at > dt_util.utcnow():
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="event_in_future"
            )
        self.store.plant(plant_id).events, changed = ev.update(
            events, event_id, at=at, note=note, event_type=event_type
        )
        self.store.async_schedule_save()
        self._async_plant_changed(plant_id)
        return changed

    @callback
    def async_delete_event(self, event_id: str) -> ev.CareEvent:
        plant_id, events = self._find_event(event_id)
        record = self.store.plant(plant_id)
        record.events, removed = ev.delete(events, event_id)
        if removed.detected and removed.event_id not in record.rejected:
            record.rejected.append(removed.event_id)  # a false detection must not come back
        self.store.async_schedule_save()
        self._async_plant_changed(plant_id)
        return removed

    @callback
    def async_add_detections(
        self, plant_id: str, detections: Sequence[CareEventSeed], *, announce: bool
    ) -> None:
        """Store detected waterings; ``announce`` fires the bus event (not for history)."""
        if not detections:
            return
        record = self.store.plant(plant_id)
        for event_id, at in detections:
            if any(e.event_id == event_id for e in record.events) or event_id in record.rejected:
                continue
            new = ev.CareEvent(event_id, ev.EventType.WATERING, at, ev.EventSource.DETECTED)
            record.events, stored = ev.record(record.events, new)
            if announce:
                self.hass.bus.async_fire(
                    EVENT_RECORDED,
                    {
                        "plant_id": plant_id,
                        "event_id": stored.event_id,
                        "event_type": stored.event_type.value,
                        "user_id": None,
                    },
                )
        self.store.async_schedule_save()

    @property
    def task_language(self) -> str:
        """Language of generated task texts: the option, or HA's language."""
        chosen = self.entry.options.get(CONF_TASK_LANGUAGE, LANGUAGE_SYSTEM)
        return self.hass.config.language if chosen == LANGUAGE_SYSTEM else str(chosen)

    def known_event_ids(self, plant_id: str) -> list[str]:
        record = self.store.plant(plant_id)
        return [*(e.event_id for e in record.events), *record.rejected]

    def events(self, plant_id: str) -> list[ev.CareEvent]:
        return list(self.store.plant(plant_id).events)

    # ----- tasks --------------------------------------------------------------------------

    def task_states(self, plant_id: str) -> dict[str, tk.TaskState]:
        return dict(self.store.plant(plant_id).tasks)

    @callback
    def async_set_task_states(self, plant_id: str, states: dict[str, tk.TaskState]) -> None:
        record = self.store.plant(plant_id)
        if states != record.tasks:
            record.tasks = states
            self.store.async_schedule_save()

    @callback
    def async_record_check(
        self,
        plant_id: str,
        answer: CheckAnswer,
        *,
        source: ev.EventSource,
        user_id: str | None = None,
    ) -> None:
        """An answer to a soil check: "check the soil" without a sensor (D-047), or a soil task
        of a pot with a sensor (D-098), stored with the reading at that moment.

        "Dry" means the soil was dry and the plant was watered: it also records the watering.
        """
        now = dt_util.utcnow()
        record = self.store.plant(plant_id)
        coordinator = self.coordinators.get(plant_id)
        snapshot = coordinator.data if coordinator is not None else None
        moisture = snapshot.moisture if snapshot is not None else None
        record.checks = [*record.checks, Check(now, answer, moisture)][-200:]
        self.store.async_schedule_save()
        if answer is CheckAnswer.DRY:
            self.async_record_event(
                plant_id, ev.EventType.WATERING, source=source, at=now, user_id=user_id
            )
        else:
            self._async_plant_changed(plant_id)

    def checks(self, plant_id: str) -> list[Check]:
        return list(self.store.plant(plant_id).checks)

    @callback
    def async_set_summary(self, at: datetime, text: str, basis: str | None = None) -> None:
        """Store a summary; ``basis`` is the deterministic text it was written from."""
        self.store.summary = self.store.summary | {
            "at": at.isoformat(),
            "text": text,
            "basis": basis or text,
        }
        self.store.async_schedule_save()
        self._async_tasks_changed()

    @callback
    def async_set_summary_shown(self, text: str, at: datetime) -> None:
        """Remember the text the Summary sensor shows and since when (kept across restarts)."""
        self.store.summary = self.store.summary | {"shown": text, "shown_at": at.isoformat()}
        self.store.async_schedule_save()

    @callback
    def async_plant_added(self, plant_id: str, now: datetime) -> datetime:
        """When the plant was first seen (stored once)."""
        record = self.store.plant(plant_id)
        if record.added is None:
            record.added = now
            self.store.async_schedule_save()
        return record.added

    @callback
    def async_set_air_since(self, plant_id: str, value: dict[str, datetime]) -> None:
        record = self.store.plant(plant_id)
        if record.air_since != value:
            record.air_since = value
            # Acknowledgements of episodes that ended are dropped.
            record.air_acknowledged = {
                k: v for k, v in record.air_acknowledged.items() if value.get(k) == v
            }
            self.store.async_schedule_save()

    @callback
    def async_set_spells(
        self, plant_id: str, dry_since: datetime | None, below_floor_since: datetime | None
    ) -> None:
        """Persist the start of the current dry spell and of the time below the safety floor."""
        record = self.store.plant(plant_id)
        if (record.dry_since, record.below_floor_since) != (dry_since, below_floor_since):
            record.dry_since = dry_since
            record.below_floor_since = below_floor_since
            self.store.async_schedule_save()

    def visible_tasks(self, today: date | None = None) -> list[tk.TaskCandidate]:
        day = today or dt_util.now().date()
        shown = [
            c
            for c in self.all_candidates()
            if tk.is_visible(c, self.store.plant(c.plant_id).tasks.get(c.key), day)
        ]
        return sorted(shown, key=tk.task_order)  # same order everywhere (D-068)

    def all_candidates(self) -> list[tk.TaskCandidate]:
        """Every plant's task candidates (each plant has its own tasks, D-084)."""
        unique = {
            c.key: c
            for coordinator in self.coordinators.values()
            if coordinator.data is not None
            for c in coordinator.data.tasks
        }
        return list(unique.values())

    def _candidate(self, key: str) -> tk.TaskCandidate:
        for candidate in self.all_candidates():
            if candidate.key == key:
                return candidate
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_task")

    @callback
    def async_task_action(
        self, key: str, action: str, user_id: str | None, source: ev.EventSource
    ) -> bool:
        """A task's button (card, notification): ``done``, ``fed`` (watered with fertilizer), or
        ``dry`` / ``moist`` for a soil check without a sensor. False when the task is gone (already done elsewhere)."""
        candidate = next((c for c in self.visible_tasks() if c.key == key), None)
        if candidate is None:
            return False
        if action == "done":
            self.async_complete_task(key, user_id, source)
        elif action == "fed" and WITH_FERTILIZER in candidate.reasons:
            # "Watered with fertilizer": the watering and the fertilizing (D-093).
            self.async_complete_task(key, user_id, source)
            self.async_record_event(
                candidate.plant_id, ev.EventType.FERTILIZING, source=source, user_id=user_id
            )
        elif action in ("dry", "moist") and action in soil_answers(candidate):
            if "estimated_check" not in candidate.reasons:
                # A pot with a sensor: the answer closes this occurrence, so the task does not
                # come back before the sensor shows the watering (D-098, D-092).
                record = self.store.plant(candidate.plant_id)
                record.tasks = tk.complete(record.tasks, key, dt_util.utcnow(), user_id)
            answer = CheckAnswer.DRY if action == "dry" else CheckAnswer.MOIST
            self.async_record_check(candidate.plant_id, answer, source=source, user_id=user_id)
        else:
            return False
        return True

    @callback
    def async_complete_task(self, key: str, user_id: str | None, source: ev.EventSource) -> None:
        candidate = self._candidate(key)
        now = dt_util.utcnow()
        record = self.store.plant(candidate.plant_id)
        record.tasks = tk.complete(record.tasks, key, now, user_id)
        self.store.async_schedule_save()
        if "estimated_check" in candidate.reasons:
            # Checked off without an answer: a new cycle that teaches nothing (D-047).
            self.async_record_check(candidate.plant_id, CheckAnswer.DONE, source=source)
        elif candidate.task_type is tk.TaskType.CUSTOM:
            self.async_record_event(
                candidate.plant_id,
                ev.EventType.CUSTOM,
                source=source,
                at=now,
                user_id=user_id,
                note=self.plant(candidate.plant_id).custom_name,
            )
        elif (event_type := TASK_EVENTS.get(candidate.task_type)) is not None:
            self.async_record_event(
                candidate.plant_id, event_type, source=source, at=now, user_id=user_id
            )
        else:
            if candidate.task_type in (tk.TaskType.AIR, tk.TaskType.TEMPERATURE):
                self._async_acknowledge_air(candidate)
            self._async_plant_changed(candidate.plant_id)

    @callback
    def _async_acknowledge_air(self, candidate: tk.TaskCandidate) -> None:
        """The air episode was dealt with: it no longer sets the plant's status (D-060)."""
        problem = candidate.reasons[0] if candidate.reasons else None
        record = self.store.plant(candidate.plant_id)
        if problem and (start := record.air_since.get(problem)) is not None:
            record.air_acknowledged = {**record.air_acknowledged, problem: start}
            self._async_plant_changed(candidate.plant_id)
        self.store.async_schedule_save()

    # ----- listeners ----------------------------------------------------------------------

    @callback
    def async_add_task_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._task_listeners.append(listener)

        @callback
        def remove() -> None:
            self._task_listeners.remove(listener)

        return remove

    @callback
    def _async_tasks_changed(self) -> None:
        for listener in list(self._task_listeners):
            listener()

    @callback
    def async_coordinator_updated(self) -> None:
        self._async_announce_tasks()
        self._async_tasks_changed()

    def _announce_once(self, plant_id: str, key: str) -> bool:
        """True the first time ``key`` is seen for this plant (persisted, pruned after 60 days)."""
        record = self.store.plant(plant_id)
        today = dt_util.now().date()
        if key in record.announced:
            return False
        cutoff = (today - timedelta(days=ANNOUNCE_RETENTION_DAYS)).isoformat()
        record.announced = {k: v for k, v in record.announced.items() if v >= cutoff}
        record.announced[key] = today.isoformat()
        self.store.async_schedule_save()
        return True

    @callback
    def _async_announce_tasks(self) -> None:
        """Fire ``soil_mate_task_due`` once for each newly visible task (brief section 7)."""
        names = self.plants()
        for task in self.visible_tasks():
            if not self._announce_once(task.plant_id, f"task:{task.key}"):
                continue
            members = [task.plant_id]
            self.hass.bus.async_fire(
                EVENT_TASK_DUE,
                {
                    "task_key": task.key,
                    "task_type": task.task_type.value,
                    "severity": task.severity.name.lower(),
                    "due": task.due.isoformat(),
                    "plant_ids": members,
                    "device_ids": self.device_ids(members),
                    "plants": [names[m].name for m in members if m in names],
                },
            )

    async def async_load_labels(self) -> None:
        self.labels = await async_get_translations(
            self.hass, self.task_language, "selector", [DOMAIN]
        )

    def anomaly_text(self, anomaly: Anomaly, plant: str) -> tuple[str, str]:
        """Title and message in the task language, ready for a notification."""
        prefix = f"component.{DOMAIN}.selector"
        label = self.labels.get(
            f"{prefix}.anomaly.options.{anomaly.kind.value}", anomaly.kind.value
        )
        template = self.labels.get(f"{prefix}.task_advice.options.{anomaly.kind.value}", "")
        values = {key: f"{value:.0f}" for key, value in anomaly.details}
        try:
            message = template.format(**values)
        except KeyError, IndexError, ValueError:
            message = ""
        return f"{plant}: {label}", message

    @callback
    def async_announce_anomalies(self, plant_id: str, anomalies: list[Anomaly]) -> None:
        """Fire ``soil_mate_anomaly`` once per anomaly episode (brief section 10)."""
        name = self.plants()[plant_id].name if plant_id in self.plants() else plant_id
        for anomaly in anomalies:
            if not self._announce_once(plant_id, f"anomaly:{anomaly.key}"):
                continue
            title, message = self.anomaly_text(anomaly, name)
            self.hass.bus.async_fire(
                EVENT_ANOMALY,
                {
                    "plant_id": plant_id,
                    "device_id": next(iter(self.device_ids([plant_id])), None),
                    "plant": name,
                    "anomaly": anomaly.kind.value,
                    "severity": anomaly.severity.value,
                    "details": dict(anomaly.details),
                    "title": title,
                    "message": message,
                },
            )

    @callback
    def _async_plant_changed(self, plant_id: str) -> None:
        if (coordinator := self.coordinators.get(plant_id)) is not None:
            coordinator.async_recompute()
        self._async_tasks_changed()

    async def async_user_name(self, user_id: str | None) -> str | None:
        if not user_id:
            return None
        user = await self.hass.auth.async_get_user(user_id)
        return user.name if user else None
