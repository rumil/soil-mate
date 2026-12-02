"""Config flow: one main entry with global options, one subentry per plant."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import probatio
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import (
    CONF_AI_TASK,
    CONF_AIR_WARNINGS,
    CONF_ANOMALIES,
    CONF_ANOMALY_WARNINGS,
    CONF_ARCHIVED,
    CONF_CALENDAR_DAYS,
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
    CONF_ROUTINE_TASKS,
    CONF_SAFETY_FLOOR,
    CONF_SCIENTIFIC_NAME,
    CONF_SENSORS,
    CONF_SPECIES_ID,
    CONF_SUMMARY_AI,
    CONF_SUMMARY_TIME,
    CONF_TASK_LANGUAGE,
    DEFAULT_CALENDAR_DAYS,
    DOMAIN,
    LANGUAGE_SYSTEM,
    MIRRORING_PLATFORMS,
    SUBENTRY_PLANT,
    TASK_LANGUAGES,
)
from .core.anomalies import AnomalyType
from .core.assignments import Role
from .core.events import EventSource, EventType
from .core.profile import ProfileError, Sensitivity, WateringStyle, validate_overrides
from .knowledge.gbif import GbifError, match_name
from .knowledge.library import Library
from .knowledge.openplantbook import (
    OpenPlantbookAuthError,
    OpenPlantbookClient,
    OpenPlantbookError,
    best_pid,
)
from .knowledge.resolver import plant_profile

_LOGGER = logging.getLogger(__name__)

CONF_NAME = "name"
CONF_QUERY = "species_query"
CONF_SPECIES = "species"
CONF_DEVICE = "device"
CONF_ALLOW_SHARED = "allow_shared"
CUSTOM_SPECIES = "custom"

# Device class (or unit) of a sensor entity → role. Never matched by entity names.
DEVICE_CLASS_ROLES: Mapping[str, Role] = {
    "moisture": Role.SOIL_MOISTURE,
    "conductivity": Role.CONDUCTIVITY,
    "temperature": Role.SOIL_TEMPERATURE,
    "illuminance": Role.ILLUMINANCE,
}
UNIT_ROLES: Mapping[str, Role] = {
    "µS/cm": Role.CONDUCTIVITY,
    "μS/cm": Role.CONDUCTIVITY,
    "lx": Role.ILLUMINANCE,
}
ROLE_FILTERS: Mapping[Role, selector.EntityWithDeviceFilterSelectorConfig] = {
    Role.SOIL_MOISTURE: {"domain": "sensor", "device_class": "moisture"},
    Role.CONDUCTIVITY: {"domain": "sensor", "device_class": "conductivity"},
    Role.SOIL_TEMPERATURE: {"domain": "sensor", "device_class": "temperature"},
    Role.ILLUMINANCE: {"domain": "sensor", "device_class": "illuminance"},
    Role.AIR_HUMIDITY: {"domain": "sensor", "device_class": "humidity"},
    Role.AIR_TEMPERATURE: {"domain": "sensor", "device_class": "temperature"},
}
OVERRIDE_FIELDS = (
    "watering_style",
    "overwatering_sensitivity",
    "air_humidity_min",
    "temperature_min",
    "temperature_max",
)


def _entity_role(entry: er.RegistryEntry, hass: HomeAssistant) -> Role | None:
    device_class = entry.device_class or entry.original_device_class
    if device_class and device_class in DEVICE_CLASS_ROLES:
        return DEVICE_CLASS_ROLES[device_class]
    state = hass.states.get(entry.entity_id)
    unit = entry.unit_of_measurement or (
        state.attributes.get("unit_of_measurement") if state else None
    )
    return UNIT_ROLES.get(unit) if unit else None


def suggest_device_sensors(hass: HomeAssistant, device_id: str) -> dict[Role, str]:
    """Map a plant sensor device's entities to roles by device class and unit."""
    found: dict[Role, str] = {}
    for entry in sorted(
        er.async_entries_for_device(er.async_get(hass), device_id), key=lambda e: e.entity_id
    ):
        if entry.domain != Platform.SENSOR or entry.disabled_by is not None:
            continue
        if (role := _entity_role(entry, hass)) is not None:
            found.setdefault(role, entry.entity_id)
    return found


def suggest_air_sensors(
    hass: HomeAssistant, area_id: str | None, exclude_device: str | None
) -> dict[Role, str]:
    """Air humidity/temperature sensors in the soil sensor's HA area (a suggestion only)."""
    if not area_id:
        return {}
    registry = er.async_get(hass)
    devices = dr.async_get(hass)
    found: dict[Role, str] = {}
    for entry in sorted(registry.entities.values(), key=lambda e: e.entity_id):
        if (
            entry.domain != Platform.SENSOR
            or entry.platform in MIRRORING_PLATFORMS
            or entry.disabled_by
        ):
            continue
        if entry.device_id and entry.device_id == exclude_device:
            continue
        device = devices.async_get(entry.device_id) if entry.device_id else None
        if (entry.area_id or (device.area_id if device else None)) != area_id:
            continue
        device_class = entry.device_class or entry.original_device_class
        role = {"humidity": Role.AIR_HUMIDITY, "temperature": Role.AIR_TEMPERATURE}.get(
            device_class or ""
        )
        if role and (
            device is None or not suggest_device_sensors(hass, device.id).get(Role.SOIL_MOISTURE)
        ):
            found.setdefault(role, entry.entity_id)
    return found


def _sensor_schema(*, area: bool = False) -> probatio.Schema:
    fields: dict[Any, Any] = {}
    if area:  # only when adding: the area of the new plant's device (D-097)
        fields[probatio.Optional(CONF_DEVICE_AREA)] = selector.AreaSelector()
    for role in Role:
        fields[probatio.Optional(role.value)] = selector.EntitySelector(
            selector.EntitySelectorConfig(filter=ROLE_FILTERS[role])
        )
    fields[probatio.Optional(CONF_ALLOW_SHARED, default=False)] = selector.BooleanSelector()
    return probatio.Schema(fields)


class SoilMateConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create the single Soil Mate entry that holds global settings."""

    VERSION = 1
    # 1.2: options of removed features dropped (D-075); 1.3: to-do list (D-081); 1.4: plant area (D-091)
    MINOR_VERSION = 4

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                title="Soil Mate",
                data={},
                options={},
            )
        return self.async_show_form(step_id="user")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return SoilMateOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_PLANT: PlantSubentryFlow}


class SoilMateOptionsFlow(OptionsFlow):
    """Global settings."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            client_id = (user_input.get(CONF_OPB_CLIENT_ID) or "").strip()
            secret = (user_input.get(CONF_OPB_CLIENT_SECRET) or "").strip()
            if bool(client_id) != bool(secret):
                errors["base"] = "openplantbook_incomplete"
            elif client_id:
                client = OpenPlantbookClient(async_get_clientsession(self.hass), client_id, secret)
                try:
                    await client.validate(dt_util.utcnow())
                except OpenPlantbookAuthError:
                    errors["base"] = "openplantbook_auth"
                except OpenPlantbookError:
                    errors["base"] = "openplantbook_unreachable"
            if not errors:
                return self.async_create_entry(
                    data={
                        CONF_CALENDAR_DAYS: int(
                            user_input.get(CONF_CALENDAR_DAYS, DEFAULT_CALENDAR_DAYS)
                        ),
                        CONF_TASK_LANGUAGE: user_input.get(CONF_TASK_LANGUAGE, LANGUAGE_SYSTEM),
                        CONF_ROUTINE_TASKS: bool(user_input.get(CONF_ROUTINE_TASKS, True)),
                        CONF_AIR_WARNINGS: bool(user_input.get(CONF_AIR_WARNINGS, True)),
                        CONF_PHOTOS: bool(user_input.get(CONF_PHOTOS, True)),
                        CONF_ANOMALIES: list(
                            user_input.get(CONF_ANOMALIES, [t.value for t in AnomalyType])
                        ),
                        CONF_AI_TASK: user_input.get(CONF_AI_TASK) or None,
                        CONF_SUMMARY_AI: bool(user_input.get(CONF_SUMMARY_AI, False)),
                        CONF_SUMMARY_TIME: user_input.get(CONF_SUMMARY_TIME) or None,
                        CONF_OPB_CLIENT_ID: client_id,
                        CONF_OPB_CLIENT_SECRET: secret,
                    }
                )
        schema = probatio.Schema(
            {
                probatio.Optional(CONF_CALENDAR_DAYS): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=1, max=60, step=1, unit_of_measurement="d")
                ),
                probatio.Optional(CONF_ROUTINE_TASKS): selector.BooleanSelector(),
                probatio.Optional(CONF_AIR_WARNINGS): selector.BooleanSelector(),
                probatio.Optional(CONF_PHOTOS): selector.BooleanSelector(),
                probatio.Optional(CONF_ANOMALIES): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[t.value for t in AnomalyType],
                        multiple=True,
                        translation_key="anomaly",
                    )
                ),
                probatio.Optional(CONF_AI_TASK): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="ai_task")
                ),
                probatio.Optional(CONF_SUMMARY_AI): selector.BooleanSelector(),
                probatio.Optional(CONF_SUMMARY_TIME): selector.TimeSelector(),
                probatio.Optional(CONF_TASK_LANGUAGE): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=list(TASK_LANGUAGES), translation_key="task_language"
                    )
                ),
                probatio.Optional(CONF_OPB_CLIENT_ID): selector.TextSelector(),
                probatio.Optional(CONF_OPB_CLIENT_SECRET): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
            }
        )
        current = {
            CONF_CALENDAR_DAYS: DEFAULT_CALENDAR_DAYS,
            CONF_TASK_LANGUAGE: LANGUAGE_SYSTEM,
            CONF_ROUTINE_TASKS: True,
            CONF_AIR_WARNINGS: True,
            CONF_PHOTOS: True,
            CONF_SUMMARY_AI: False,
            CONF_ANOMALIES: [t.value for t in AnomalyType],
        } | dict(self.config_entry.options)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or current),
            errors=errors,
        )


class PlantSubentryFlow(ConfigSubentryFlow):
    """Add or reconfigure a plant."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._name: str = ""
        self._query: str = ""
        self._options: dict[str, tuple[str | None, str | None, int | None]] = {}
        self._device_id: str | None = None

    # ----- helpers -----------------------------------------------------------------------

    async def _library(self) -> Library:
        entry = self._get_entry()
        runtime = getattr(entry, "runtime_data", None)
        if runtime is not None:
            return runtime.manager.library  # type: ignore[no-any-return]
        return await self.hass.async_add_executor_job(Library.load)

    def _other_plants_sensor(self, entity_id: str, exclude: str | None) -> str | None:
        """Name of an active plant (other than ``exclude``) already using this soil sensor."""
        for subentry in self._get_entry().get_subentries_of_type(SUBENTRY_PLANT):
            if subentry.subentry_id == exclude or subentry.data.get(CONF_ARCHIVED):
                continue
            if (subentry.data.get(CONF_SENSORS) or {}).get(Role.SOIL_MOISTURE.value) == entity_id:
                return subentry.title
        return None

    async def _fetch_external(self, scientific_name: str) -> None:
        """Cache OpenPlantbook data for a species outside the library (optional)."""
        entry = self._get_entry()
        client_id = entry.options.get(CONF_OPB_CLIENT_ID)
        secret = entry.options.get(CONF_OPB_CLIENT_SECRET)
        runtime = getattr(entry, "runtime_data", None)
        if not client_id or not secret or runtime is None:
            return
        client = OpenPlantbookClient(async_get_clientsession(self.hass), client_id, secret)
        now = dt_util.utcnow()
        try:
            pid = best_pid(await client.search(scientific_name, now), scientific_name)
            detail = await client.detail(pid, now) if pid else None
        except OpenPlantbookError as err:
            _LOGGER.info("OpenPlantbook lookup for %s failed: %s", scientific_name, err)
            return
        if detail:
            runtime.manager.knowledge.async_put(
                scientific_name.casefold(), {"fetched": now.isoformat(), "openplantbook": detail}
            )

    # ----- add -----------------------------------------------------------------------------

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        if user_input is not None:
            self._name = user_input[CONF_NAME].strip()
            self._query = (user_input.get(CONF_QUERY) or self._name).strip()
            return await self.async_step_species()
        schema = probatio.Schema(
            {
                probatio.Required(CONF_NAME): selector.TextSelector(),
                probatio.Optional(CONF_QUERY): selector.TextSelector(),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_species(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if user_input is not None:
            species_id, scientific_name, gbif_key = self._options[user_input[CONF_SPECIES]]
            self._data |= {
                CONF_SPECIES_ID: species_id,
                CONF_SCIENTIFIC_NAME: scientific_name,
                CONF_GBIF_KEY: gbif_key,
            }
            if species_id is None and scientific_name:
                await self._fetch_external(scientific_name)
                self._data[CONF_EXTERNAL_ACCEPTED] = False
            if self.source == SOURCE_RECONFIGURE:
                return self.async_update_and_abort(
                    self._get_entry(), self._get_reconfigure_subentry(), data_updates=self._data
                )
            return await self.async_step_device()

        library = await self._library()
        language = self.hass.config.language.split("-")[0]
        self._options = {}
        choices: list[selector.SelectOptionDict] = []
        for entry in library.search(self._query):
            key = f"lib:{entry.species_id}"
            self._options[key] = (entry.species_id, entry.scientific_name, entry.gbif_key)
            choices.append({"value": key, "label": entry.label(language)})
        if not choices:
            try:
                found = await match_name(async_get_clientsession(self.hass), self._query)
            except GbifError:
                found = None
            if found is not None:
                in_library = library.by_scientific_name(found.canonical_name)
                if in_library is not None:
                    key = f"lib:{in_library.species_id}"
                    self._options[key] = (
                        in_library.species_id,
                        in_library.scientific_name,
                        in_library.gbif_key,
                    )
                    choices.append({"value": key, "label": in_library.label(language)})
                else:
                    key = f"gbif:{found.key}"
                    self._options[key] = (None, found.canonical_name, found.key)
                    choices.append({"value": key, "label": f"{found.scientific_name} (GBIF)"})
        self._options[CUSTOM_SPECIES] = (None, None, None)
        choices.append({"value": CUSTOM_SPECIES, "label": CUSTOM_SPECIES})
        schema = probatio.Schema(
            {
                probatio.Required(
                    CONF_SPECIES, default=choices[0]["value"]
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=choices,
                        mode=selector.SelectSelectorMode.LIST,
                        translation_key="species_choice",
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="species", data_schema=schema, description_placeholders={"query": self._query}
        )

    async def async_step_device(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if user_input is not None:
            self._device_id = user_input.get(CONF_DEVICE)
            return await self.async_step_sensors()
        schema = probatio.Schema(
            {
                probatio.Optional(CONF_DEVICE): selector.DeviceSelector(
                    selector.DeviceSelectorConfig(
                        entity={"domain": "sensor", "device_class": "moisture"}
                    )
                )
            }
        )
        return self.async_show_form(step_id="device", data_schema=schema)

    async def async_step_sensors(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {"plant": ""}
        exclude = (
            self._get_reconfigure_subentry().subentry_id
            if self.source == SOURCE_RECONFIGURE
            else None
        )
        if user_input is not None:
            sensors = {
                role.value: user_input[role.value] for role in Role if user_input.get(role.value)
            }
            soil = sensors.get(Role.SOIL_MOISTURE.value)
            other = self._other_plants_sensor(soil, exclude) if soil else None
            if other and not user_input.get(CONF_ALLOW_SHARED):
                errors["base"] = "sensor_in_use"
                placeholders["plant"] = other
            else:
                self._data |= {CONF_SENSORS: sensors}
                if self.source != SOURCE_RECONFIGURE:
                    self._data[CONF_DEVICE_AREA] = user_input.get(CONF_DEVICE_AREA) or None
                if self.source == SOURCE_RECONFIGURE:
                    return self.async_update_and_abort(
                        self._get_entry(), self._get_reconfigure_subentry(), data_updates=self._data
                    )
                if not sensors.get(Role.SOIL_MOISTURE.value):
                    # Without a sensor the pot drives the estimate: ask now, not later (D-064).
                    return await self.async_step_pot()
                return self._create_plant()
        if user_input is None:
            if self.source == SOURCE_RECONFIGURE:
                data = self._get_reconfigure_subentry().data
                suggested: dict[str, Any] = dict(data.get(CONF_SENSORS) or {})
            else:
                device_roles = (
                    suggest_device_sensors(self.hass, self._device_id) if self._device_id else {}
                )
                device = (
                    dr.async_get(self.hass).async_get(self._device_id) if self._device_id else None
                )
                # Air sensors near the soil sensor (same HA area) are only a suggestion.
                area_id = device.area_id if device else None
                air = suggest_air_sensors(self.hass, area_id, self._device_id)
                suggested = {r.value: e for r, e in (device_roles | air).items()}
                if area_id:  # like Home Assistant asks for a new device's room
                    suggested[CONF_DEVICE_AREA] = area_id
        else:
            suggested = user_input
        return self.async_show_form(
            step_id="sensors",
            data_schema=self.add_suggested_values_to_schema(
                _sensor_schema(area=self.source != SOURCE_RECONFIGURE), suggested
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    # ----- reconfigure -------------------------------------------------------------------------

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return self.async_show_menu(
            step_id="reconfigure",
            menu_options=[
                "past_care",
                "sensors",
                "change_species",
                "care",
                "routines",
                "pot",
                "archive",
            ],
        )

    async def async_step_past_care(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Record care done earlier, e.g. a repotting a few days ago (D-095). A repotting resets
        the pot's calibration from its time, so the real date matters."""
        entry = self._get_entry()
        runtime = getattr(entry, "runtime_data", None)
        if runtime is None:
            return self.async_abort(reason="not_loaded")
        errors: dict[str, str] = {}
        if user_input is not None:
            at = dt_util.parse_datetime(str(user_input[CONF_AT]))
            if at is not None and at.tzinfo is None:
                at = at.replace(tzinfo=dt_util.get_default_time_zone())
            if at is None:
                errors[CONF_AT] = "invalid_time"
            elif at > dt_util.now():
                errors[CONF_AT] = "event_in_future"
            else:
                event = runtime.manager.async_record_event(
                    self._get_reconfigure_subentry().subentry_id,
                    EventType(user_input[CONF_EVENT_TYPE]),
                    source=EventSource.SERVICE,
                    at=at,
                    user_id=self.context.get("user_id"),
                    note=(user_input.get(CONF_NOTE) or "").strip() or None,
                )
                return self.async_abort(
                    reason="event_recorded",
                    description_placeholders={
                        "when": dt_util.as_local(event.at).strftime("%Y-%m-%d %H:%M")
                    },
                )
        schema = probatio.Schema(
            {
                probatio.Required(CONF_EVENT_TYPE): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[t.value for t in PAST_CARE], translation_key="event_type"
                    )
                ),
                probatio.Required(CONF_AT): selector.DateTimeSelector(),
                probatio.Optional(CONF_NOTE): selector.TextSelector(),
            }
        )
        suggested = user_input or {
            CONF_EVENT_TYPE: EventType.REPOTTING.value,
            CONF_AT: dt_util.now().strftime("%Y-%m-%d %H:%M:00"),
        }
        return self.async_show_form(
            step_id="past_care",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    async def async_step_change_species(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if user_input is not None:
            self._query = user_input[CONF_QUERY].strip()
            return await self.async_step_species()
        schema = probatio.Schema({probatio.Required(CONF_QUERY): selector.TextSelector()})
        return self.async_show_form(step_id="change_species", data_schema=schema)

    async def async_step_care(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        subentry = self._get_reconfigure_subentry()
        data = subentry.data
        library = await self._library()
        base = plant_profile(
            library,
            species_id=data.get(CONF_SPECIES_ID),
            scientific_name=data.get(CONF_SCIENTIFIC_NAME),
            overrides={},
        )
        errors: dict[str, str] = {}
        if user_input is not None:
            raw = {k: user_input[k] for k in OVERRIDE_FIELDS if user_input.get(k) not in (None, "")}
            overrides: dict[str, Any] = {}
            try:
                overrides = dict(validate_overrides(raw, base))
            except ProfileError as err:
                errors[err.field_name] = "invalid_value"
            floor, threshold = (
                user_input.get(k) for k in (CONF_SAFETY_FLOOR, CONF_MANUAL_THRESHOLD)
            )
            if floor is not None and threshold is not None and floor > threshold:
                errors[CONF_SAFETY_FLOOR] = "floor_above_threshold"
            if not errors:
                updates = {
                    CONF_OVERRIDES: {
                        k: (v.value if hasattr(v, "value") else v) for k, v in overrides.items()
                    },
                    CONF_MANUAL_THRESHOLD: user_input.get(CONF_MANUAL_THRESHOLD),
                    CONF_SAFETY_FLOOR: user_input.get(CONF_SAFETY_FLOOR),
                    CONF_EXTERNAL_ACCEPTED: bool(
                        user_input.get(CONF_EXTERNAL_ACCEPTED, data.get(CONF_EXTERNAL_ACCEPTED))
                    ),
                }
                return self.async_update_and_abort(
                    self._get_entry(), subentry, data_updates=updates
                )
        fields: dict[Any, Any] = {
            probatio.Optional("watering_style"): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[s.value for s in WateringStyle], translation_key="watering_style"
                )
            ),
            probatio.Optional("overwatering_sensitivity"): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[s.value for s in Sensitivity], translation_key="sensitivity"
                )
            ),
            probatio.Optional("air_humidity_min"): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=90, step=1, unit_of_measurement="%")
            ),
            probatio.Optional("temperature_min"): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=30, step=1, unit_of_measurement="°C")
            ),
            probatio.Optional("temperature_max"): selector.NumberSelector(
                selector.NumberSelectorConfig(min=15, max=45, step=1, unit_of_measurement="°C")
            ),
            probatio.Optional(CONF_MANUAL_THRESHOLD): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=90, step=1, unit_of_measurement="%")
            ),
            probatio.Optional(CONF_SAFETY_FLOOR): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=40, step=1, unit_of_measurement="%")
            ),
        }
        if not data.get(CONF_SPECIES_ID) and data.get(CONF_SCIENTIFIC_NAME):
            fields[probatio.Optional(CONF_EXTERNAL_ACCEPTED)] = selector.BooleanSelector()
        suggested = dict(data.get(CONF_OVERRIDES) or {}) | {
            CONF_MANUAL_THRESHOLD: data.get(CONF_MANUAL_THRESHOLD),
            CONF_SAFETY_FLOOR: data.get(CONF_SAFETY_FLOOR),
            CONF_EXTERNAL_ACCEPTED: data.get(CONF_EXTERNAL_ACCEPTED, False),
        }
        profile_text = ", ".join(f"{k}: {_plain(base[k])}" for k in OVERRIDE_FIELDS)
        return self.async_show_form(
            step_id="care",
            data_schema=self.add_suggested_values_to_schema(
                probatio.Schema(fields), user_input or suggested
            ),
            errors=errors,
            description_placeholders={"profile": profile_text},
        )

    async def async_step_routines(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Routine tasks: fertilizing, repotting, rotating, cleaning, one custom task, air."""
        subentry = self._get_reconfigure_subentry()
        data = subentry.data
        errors: dict[str, str] = {}
        if user_input is not None:
            name = (user_input.get(CONF_CUSTOM_NAME) or "").strip()
            days = int(user_input.get(CONF_CUSTOM_DAYS) or 0)
            if bool(name) != bool(days):
                errors[CONF_CUSTOM_NAME] = "custom_incomplete"
            else:
                updates = {
                    CONF_FERTILIZING_MODE: user_input[CONF_FERTILIZING_MODE],
                    CONF_FERTILIZING_DAYS: _opt_int(user_input.get(CONF_FERTILIZING_DAYS)),
                    CONF_REPOT_MONTHS: _opt_int(user_input.get(CONF_REPOT_MONTHS)),
                    CONF_ROTATE_DAYS: int(user_input.get(CONF_ROTATE_DAYS) or 0),
                    CONF_CLEAN_DAYS: int(user_input.get(CONF_CLEAN_DAYS) or 0),
                    CONF_CUSTOM_NAME: name or None,
                    CONF_CUSTOM_DAYS: days,
                    CONF_PAUSE_IN_REST: bool(user_input.get(CONF_PAUSE_IN_REST, False)),
                    CONF_AIR_WARNINGS: bool(user_input.get(CONF_AIR_WARNINGS, True)),
                    CONF_ANOMALY_WARNINGS: bool(user_input.get(CONF_ANOMALY_WARNINGS, True)),
                    CONF_HUMIDIFIER: bool(user_input.get(CONF_HUMIDIFIER, False)),
                    CONF_PHOTO: bool(user_input.get(CONF_PHOTO, True)),
                }
                return self.async_update_and_abort(
                    self._get_entry(), subentry, data_updates=updates
                )
        library = await self._library()
        profile = plant_profile(
            library,
            species_id=data.get(CONF_SPECIES_ID),
            scientific_name=data.get(CONF_SCIENTIFIC_NAME),
            overrides=dict(data.get(CONF_OVERRIDES) or {}),
        )
        number = selector.NumberSelectorConfig
        schema = probatio.Schema(
            {
                probatio.Required(CONF_FERTILIZING_MODE): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=["off", "liquid", "long_acting"],
                        translation_key="fertilizing_mode",
                    )
                ),
                probatio.Optional(CONF_FERTILIZING_DAYS): selector.NumberSelector(
                    number(min=7, max=180, step=1, unit_of_measurement="d")
                ),
                probatio.Optional(CONF_REPOT_MONTHS): selector.NumberSelector(
                    number(min=0, max=120, step=1, unit_of_measurement="mo")
                ),
                probatio.Optional(CONF_ROTATE_DAYS): selector.NumberSelector(
                    number(min=0, max=90, step=1, unit_of_measurement="d")
                ),
                probatio.Optional(CONF_CLEAN_DAYS): selector.NumberSelector(
                    number(min=0, max=180, step=1, unit_of_measurement="d")
                ),
                probatio.Optional(CONF_CUSTOM_NAME): selector.TextSelector(),
                probatio.Optional(CONF_CUSTOM_DAYS): selector.NumberSelector(
                    number(min=0, max=365, step=1, unit_of_measurement="d")
                ),
                probatio.Optional(CONF_PAUSE_IN_REST): selector.BooleanSelector(),
                probatio.Optional(CONF_AIR_WARNINGS): selector.BooleanSelector(),
                probatio.Optional(CONF_ANOMALY_WARNINGS): selector.BooleanSelector(),
                probatio.Optional(CONF_HUMIDIFIER): selector.BooleanSelector(),
                probatio.Optional(CONF_PHOTO): selector.BooleanSelector(),
            }
        )
        current = {
            CONF_FERTILIZING_MODE: data.get(CONF_FERTILIZING_MODE) or "liquid",
            CONF_FERTILIZING_DAYS: data.get(CONF_FERTILIZING_DAYS),
            CONF_REPOT_MONTHS: data.get(CONF_REPOT_MONTHS),
            CONF_ROTATE_DAYS: data.get(CONF_ROTATE_DAYS, 0),
            CONF_CLEAN_DAYS: data.get(CONF_CLEAN_DAYS, 0),
            CONF_CUSTOM_NAME: data.get(CONF_CUSTOM_NAME),
            CONF_CUSTOM_DAYS: data.get(CONF_CUSTOM_DAYS, 0),
            CONF_PAUSE_IN_REST: data.get(CONF_PAUSE_IN_REST, False),
            CONF_AIR_WARNINGS: data.get(CONF_AIR_WARNINGS, True),
            CONF_ANOMALY_WARNINGS: data.get(CONF_ANOMALY_WARNINGS, True),
            CONF_HUMIDIFIER: data.get(CONF_HUMIDIFIER, False),
            CONF_PHOTO: data.get(CONF_PHOTO, True),
        }
        months = ", ".join(str(m) for m in profile["fertilizing_months"])
        rest = ", ".join(str(m) for m in profile["dormancy_months"]) or "-"
        return self.async_show_form(
            step_id="routines",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or current),
            errors=errors,
            description_placeholders={
                "fertilizing_days": str(profile["fertilizing_interval_days"]),
                "fertilizing_months": months,
                "repot_months": str(profile["repot_interval_months"]),
                "rest_months": rest,
            },
        )

    def _create_plant(self) -> SubentryFlowResult:
        return self.async_create_entry(
            title=self._name,
            data={
                CONF_ARCHIVED: False,
                CONF_OVERRIDES: {},
                CONF_MANUAL_THRESHOLD: None,
                CONF_EXTERNAL_ACCEPTED: False,
            }
            | self._data,
        )

    async def async_step_pot(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Optional pot data: refines the estimate for plants without a sensor (D-047)."""
        adding = self.source != SOURCE_RECONFIGURE
        data = self._data if adding else self._get_reconfigure_subentry().data
        keys = (
            CONF_POT_DIAMETER,
            CONF_POT_HEIGHT,
            CONF_POT_MATERIAL,
            CONF_POT_SUBSTRATE,
            CONF_POT_LIGHT,
        )
        if user_input is not None:
            updates = {key: user_input.get(key) or None for key in keys}
            if adding:
                self._data |= updates
                return self._create_plant()
            return self.async_update_and_abort(
                self._get_entry(), self._get_reconfigure_subentry(), data_updates=updates
            )

        def choice(key: str, options: list[str]) -> selector.SelectSelector:
            return selector.SelectSelector(
                selector.SelectSelectorConfig(options=options, translation_key=key)
            )

        schema = probatio.Schema(
            {
                probatio.Optional(CONF_POT_DIAMETER): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=5, max=80, step=1, unit_of_measurement="cm")
                ),
                probatio.Optional(CONF_POT_HEIGHT): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=5, max=80, step=1, unit_of_measurement="cm")
                ),
                probatio.Optional(CONF_POT_MATERIAL): choice(
                    CONF_POT_MATERIAL, ["plastic", "glazed", "terracotta", "self_watering"]
                ),
                probatio.Optional(CONF_POT_SUBSTRATE): choice(
                    CONF_POT_SUBSTRATE, ["standard", "airy", "cactus", "peat"]
                ),
                probatio.Optional(CONF_POT_LIGHT): choice(
                    CONF_POT_LIGHT, ["low", "medium", "bright"]
                ),
            }
        )
        current = {key: data.get(key) for key in keys}
        return self.async_show_form(
            step_id="pot",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or current),
        )

    async def async_step_archive(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        subentry = self._get_reconfigure_subentry()
        if user_input is not None:
            return self.async_update_and_abort(
                self._get_entry(),
                subentry,
                data_updates={CONF_ARCHIVED: bool(user_input[CONF_ARCHIVED])},
            )
        schema = probatio.Schema({probatio.Required(CONF_ARCHIVED): selector.BooleanSelector()})
        return self.async_show_form(
            step_id="archive",
            data_schema=self.add_suggested_values_to_schema(
                schema, {CONF_ARCHIVED: subentry.data.get(CONF_ARCHIVED, False)}
            ),
        )


CONF_EVENT_TYPE = "event_type"
CONF_AT = "at"
CONF_NOTE = "note"
# Care that can be recorded afterwards (the same kinds as the record_event action).
PAST_CARE = (
    EventType.REPOTTING,
    EventType.WATERING,
    EventType.FERTILIZING,
    EventType.PRUNING,
    EventType.CLEANING,
    EventType.ROTATING,
    EventType.MISTING,
    EventType.CUSTOM,
)


def _opt_int(value: Any) -> int | None:
    return None if value in (None, "") else int(value)


def _plain(value: Any) -> Any:
    return value.value if hasattr(value, "value") else value
