"""Optional AI Task features (brief 9.2, 9.3): a daily summary and profiles for unknown species.

The model only describes data computed here (summary) or fills our schema (profile). Every value it
returns is validated by the same safety rules as any profile; values that contradict
OpenPlantbook are flagged and left out; a generated profile affects tasks only after the user
accepts it in the plant's care profile step (and acceptance is reset when it is generated again).
"""

from __future__ import annotations

import logging
from typing import Any

import probatio
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util

from .const import CONF_AI_TASK, CONF_EXTERNAL_ACCEPTED, CONF_SUMMARY_AI, DOMAIN
from .core.profile import FIELDS, ProfileError, Sensitivity, WateringStyle, normalize
from .manager import SoilMateManager
from .overview import async_labels
from .summary import checked_sentences, summary_lines, summary_text

_LOGGER = logging.getLogger(__name__)

# Generated temperatures further than this from OpenPlantbook's range are flagged (°C).
CONSISTENCY_MARGIN = 5

SUMMARY_INSTRUCTIONS = (
    "Reword each numbered line below as one short, natural sentence for the household, in the "
    "language with code '{language}'. Keep every plant and room name of the line and add no "
    "other name. Keep dates exactly as written. Do not add facts, dates, numbers or advice, and "
    "do not merge lines: one "
    "sentence per line, in the same order.\n\n{lines}"
)
SUMMARY_STRUCTURE = probatio.Schema(
    {
        probatio.Required("sentences"): selector.TextSelector(
            selector.TextSelectorConfig(multiple=True)
        )
    }
)

PROFILE_INSTRUCTIONS = (
    "Fill a care profile for the houseplant species {name} grown indoors in a heated home in a "
    "temperate climate, from established horticultural knowledge. Use these meanings: "
    "watering_style keep_moist (soil slightly moist all the time), top_dry (let the top 2-3 cm dry), "
    "mostly_dry (let most of the soil dry); overwatering_sensitivity low/medium/high; "
    "air_humidity_min in %; temperature_min/max in °C for healthy growth; dormancy_months are the "
    "months of slow growth (numbers 1-12, may be empty); fertilizing_months when to feed; "
    "fertilizing_interval_days; repot_interval_months; toxic_to_pets true/false; wet_leaves_ok "
    "(false when water on the leaves causes spots or rot, e.g. hairy leaves); base_drying_days "
    "from watering until the soil is 'dry' for the watering style in a 15 cm pot. Be cautious when "
    "unsure. In 'rationale' explain the main choices in two sentences.{reference}"
)


def _months() -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(options=[str(m) for m in range(1, 13)], multiple=True)
    )


def _number(low: float, high: float) -> selector.NumberSelector:
    return selector.NumberSelector(selector.NumberSelectorConfig(min=low, max=high, step=1))


PROFILE_STRUCTURE = probatio.Schema(
    {
        probatio.Required("watering_style"): selector.SelectSelector(
            selector.SelectSelectorConfig(options=[s.value for s in WateringStyle])
        ),
        probatio.Required("overwatering_sensitivity"): selector.SelectSelector(
            selector.SelectSelectorConfig(options=[s.value for s in Sensitivity])
        ),
        probatio.Required("air_humidity_min"): _number(0, 90),
        probatio.Required("temperature_min"): _number(0, 30),
        probatio.Required("temperature_max"): _number(15, 45),
        probatio.Required("dormancy_months"): _months(),
        probatio.Required("dormancy_reduce_watering"): selector.BooleanSelector(),
        probatio.Required("dormancy_no_fertilizing"): selector.BooleanSelector(),
        probatio.Required("fertilizing_months"): _months(),
        probatio.Required("fertilizing_interval_days"): _number(7, 180),
        probatio.Required("repot_interval_months"): _number(6, 120),
        probatio.Required("toxic_to_pets"): selector.BooleanSelector(),
        probatio.Required("wet_leaves_ok"): selector.BooleanSelector(),
        probatio.Required("base_drying_days"): _number(2, 60),
        probatio.Required("rationale"): selector.TextSelector(),
    }
)


def _ai_entity(manager: SoilMateManager) -> str:
    entity_id = manager.entry.options.get(CONF_AI_TASK)
    if not entity_id:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_ai_task")
    return str(entity_id)


async def async_generate_summary(hass: HomeAssistant, manager: SoilMateManager) -> dict[str, Any]:
    """Today's summary: the deterministic text, reworded by AI when chosen and checked (D-062)."""
    from homeassistant.components.ai_task import async_generate_data  # noqa: PLC0415

    language = manager.task_language
    labels = await async_labels(hass, language)
    lines = summary_lines(hass, manager, labels, language)
    basis = summary_text(lines)
    text, reworded = basis, False
    if manager.entry.options.get(CONF_SUMMARY_AI):
        entity_id = _ai_entity(manager)
        numbered = "\n".join(f"{n}. {line.text}" for n, line in enumerate(lines, start=1))
        result = await async_generate_data(
            hass,
            task_name="Soil Mate summary",
            entity_id=entity_id,
            instructions=SUMMARY_INSTRUCTIONS.format(language=language, lines=numbered),
            structure=SUMMARY_STRUCTURE,
        )
        raw = result.data.get("sentences") if isinstance(result.data, dict) else None
        sentences = [str(s) for s in raw] if isinstance(raw, list) else []
        known = [p.name for p in manager.plants().values()] + [
            n for line in lines for n in line.names
        ]
        checked = checked_sentences(sentences, lines, known)
        if checked is None:
            _LOGGER.info("AI summary left out: a sentence changed the plants of its line")
        else:
            text, reworded = checked, True
    manager.async_set_summary(dt_util.utcnow(), text, basis)
    return {"generated_at": dt_util.utcnow().isoformat(), "text": text, "reworded": reworded}


def check_generated(
    raw: dict[str, Any], reference: dict[str, Any] | None
) -> tuple[dict[str, Any], list[str]]:
    """Valid values and the fields left out (invalid, or contradicting OpenPlantbook)."""
    values: dict[str, Any] = {}
    flagged: list[str] = []
    for name in FIELDS:
        if name not in raw:
            continue
        value = raw[name]
        if name.endswith("_months") and isinstance(value, list):
            value = [int(v) for v in value]
        try:
            values[name] = normalize(name, value)
        except ProfileError, ValueError, TypeError:
            flagged.append(name)
    if reference:
        for name, key in (("temperature_min", "min_temp"), ("temperature_max", "max_temp")):
            ref = reference.get(key)
            if (
                name in values
                and isinstance(ref, int | float)
                and abs(values[name] - ref) > CONSISTENCY_MARGIN
            ):
                values.pop(name)
                flagged.append(name)
    if (
        "temperature_min" in values
        and "temperature_max" in values
        and values["temperature_max"] - values["temperature_min"] < 5
    ):
        values.pop("temperature_max")
        flagged.append("temperature_max")
    return values, sorted(set(flagged))


async def async_generate_profile(
    hass: HomeAssistant, manager: SoilMateManager, plant_id: str
) -> dict[str, Any]:
    """Generate a profile for a species outside the library; it waits for the user's acceptance."""
    from homeassistant.components.ai_task import async_generate_data  # noqa: PLC0415

    plant = manager.plant(plant_id)
    if plant.species_id or not plant.scientific_name:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="profile_in_library"
        )
    entity_id = _ai_entity(manager)
    key = plant.scientific_name.casefold()
    cached = dict(manager.knowledge.get(key) or {})
    reference = cached.get("openplantbook")
    hint = ""
    if reference:
        hint = (
            f" OpenPlantbook lists min_temp {reference.get('min_temp')} °C and max_temp "
            f"{reference.get('max_temp')} °C; stay consistent with it."
        )
    result = await async_generate_data(
        hass,
        task_name="Soil Mate profile",
        entity_id=entity_id,
        instructions=PROFILE_INSTRUCTIONS.format(name=plant.scientific_name, reference=hint),
        structure=PROFILE_STRUCTURE,
    )
    raw = dict(result.data) if isinstance(result.data, dict) else {}
    values, flagged = check_generated(raw, reference)
    cached["ai"] = {
        "generated": dt_util.utcnow().isoformat(),
        "values": values,
        "flagged": flagged,
        "rationale": str(raw.get("rationale", ""))[:500],
    }
    manager.knowledge.async_put(key, cached)
    # New data must be accepted again before it affects tasks.
    subentry = manager.entry.subentries[plant_id]
    if subentry.data.get(CONF_EXTERNAL_ACCEPTED):
        hass.config_entries.async_update_subentry(
            manager.entry, subentry, data={**subentry.data, CONF_EXTERNAL_ACCEPTED: False}
        )
    return {"values": values, "flagged": flagged, "accepted": False}
