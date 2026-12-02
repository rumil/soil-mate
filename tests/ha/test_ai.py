"""AI Task features (brief 9.2, 9.3), with the AI Task call patched."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.ai_task import GenDataTaskResult
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.soil_mate.ai import check_generated
from custom_components.soil_mate.const import DOMAIN
from custom_components.soil_mate.core.tasks import Severity, TaskCandidate, TaskType, task_order
from custom_components.soil_mate.summary import Line, checked_sentences, summary_lines, summary_text

from .conftest import FakeSensor, plant_subentry
from .test_plants import setup

AI = {"ai_task_entity": "ai_task.helper"}
TARGET = "homeassistant.components.ai_task.async_generate_data"


def _result(data: Any) -> GenDataTaskResult:
    return GenDataTaskResult(conversation_id="c1", data=data)


async def test_summary_is_plain_text_from_the_tasks_without_ai(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    """D-062: always current, never an AI call unless rewording is chosen."""
    probe = make_sensor("a1", moisture="12")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        ),
        options=AI,
    )
    await setup(hass, entry)
    summary = hass.states.get("sensor.soil_mate_summary")
    assert summary.attributes["text"] == "Check the soil with a finger: Lily."
    with patch(TARGET, AsyncMock()) as gen:
        response = await hass.services.async_call(
            DOMAIN, "generate_summary", {}, blocking=True, return_response=True
        )
    gen.assert_not_called()
    assert response["text"] == "Check the soil with a finger: Lily."  # type: ignore[index]


async def test_ai_rewords_each_line_and_is_checked(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1", moisture="12")
    other = make_sensor("b2", moisture="40")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        ),
        plant_subentry(
            "Fig", sensors={"soil_moisture": other.entities["moisture"]}, subentry_id="p2"
        ),
        options=AI | {"summary_ai": True},
    )
    await setup(hass, entry)

    async def generate(reply: Any) -> dict[str, Any]:
        with patch(TARGET, AsyncMock(return_value=_result(reply))) as gen:
            response = await hass.services.async_call(
                DOMAIN, "generate_summary", {}, blocking=True, return_response=True
            )
        assert "1. Check the soil with a finger: Lily." in gen.call_args.kwargs["instructions"]
        assert gen.call_args.kwargs["structure"] is not None
        return response  # type: ignore[return-value]

    good = await generate({"sentences": ["Lily could use a quick finger test of its soil."]})
    assert good["reworded"] is True
    text = hass.states.get("sensor.soil_mate_summary").attributes["text"]
    assert text == "Lily could use a quick finger test of its soil."
    # A sentence that drags another plant into the action is not used.
    merged = await generate({"sentences": ["Lily and Fig need their soil checked."]})
    assert merged["reworded"] is False and merged["text"] == "Check the soil with a finger: Lily."
    assert hass.states.get("sensor.soil_mate_summary").attributes["text"] == merged["text"]
    # Wrong number of sentences, or nothing usable: the plain text stays.
    assert (await generate({"sentences": []}))["reworded"] is False
    assert (await generate("Lily needs a check."))["reworded"] is False


async def test_rewording_chosen_in_the_options_runs_at_the_summary_time(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    """v0.8.0 did not save `summary_ai`, so the daily rewording never ran."""
    probe = make_sensor("a1", moisture="12")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    await setup(hass, entry)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], AI | {"summary_ai": True, "summary_time": "07:30:00"}
    )
    await hass.async_block_till_done()  # the entry reloads with the new options
    assert entry.options["summary_ai"] is True
    reply = {"sentences": ["Lily could use a quick finger test of its soil."]}
    with patch(TARGET, AsyncMock(return_value=_result(reply))) as gen:
        now = dt_util.now()
        at = now.replace(hour=7, minute=30, second=0, microsecond=0)
        async_fire_time_changed(hass, at if at > now else at + timedelta(days=1))
        await hass.async_block_till_done()
    gen.assert_called_once()
    text = hass.states.get("sensor.soil_mate_summary").attributes["text"]
    assert text == "Lily could use a quick finger test of its soil."


def test_a_merged_sentence_is_rejected() -> None:
    """An AI summary seen in a trial of v0.6.0 put two actions into one sentence and so told the
    household to water plants that only had dry air (names replaced)."""
    lines = [
        Line("Podlej", ("Monstera",), ("Monstera",)),
        Line(
            "Za suche powietrze",
            ("Pokój A (Grubosz, Monstera, Paprotka, Zamiokulkas)",),
            ("Pokój A", "Grubosz", "Monstera", "Paprotka", "Zamiokulkas"),
        ),
    ]
    known = ["Monstera", "Grubosz", "Paprotka", "Zamiokulkas", "Fikus", "Pokój A"]
    bad = [
        "Zamiokulkasa, Grubosza, Paprotkę i Monsterę należy podlać lub zapewnić im wyższą "
        "wilgotność powietrza.",
        "Monsterę dodatkowo trzeba natychmiast podlać.",
    ]
    assert checked_sentences(bad, lines, known) is None
    good = [
        "Monsterę trzeba podlać.",
        "W pokoju A powietrze jest za suche dla Grubosza, Monstery, Paprotki i Zamiokulkasa.",
    ]
    assert checked_sentences(good, lines, known) == " ".join(good)


def test_a_changed_date_is_rejected() -> None:
    lines = [Line("Coming up", ("Fig (Dec 3)",), ("Fig",), ("Dec 3",))]
    assert checked_sentences(["Fig will need water on Dec 5."], lines, ["Fig"]) is None
    assert checked_sentences(["Fig will need water on Dec 3."], lines, ["Fig"]) is not None


async def test_summary_time_survives_a_reload(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    """Review: a restart is not a new summary when the text is the same."""
    probe = make_sensor("a1", moisture="12")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    await setup(hass, entry)
    before = hass.states.get("sensor.soil_mate_summary").state
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.soil_mate_summary").state == before


async def test_no_ai_entity_is_a_clear_error(
    hass: HomeAssistant, make_entry: Callable[..., MockConfigEntry]
) -> None:
    entry = make_entry(
        plant_subentry("Lily", subentry_id="p1"),
        options={"summary_ai": True},
    )
    await setup(hass, entry)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "generate_summary", {}, blocking=True, return_response=True
        )


def test_generated_values_are_checked() -> None:
    raw = {
        "watering_style": "top_dry",
        "air_humidity_min": 120,  # outside the rules
        "temperature_min": 2,  # contradicts OpenPlantbook (15)
        "temperature_max": 30,
        "dormancy_months": ["11", "12"],
        "rationale": "x",
    }
    values, flagged = check_generated(raw, {"min_temp": 15, "max_temp": 32})
    assert values["watering_style"] == "top_dry" and values["dormancy_months"] == [11, 12]
    assert flagged == ["air_humidity_min", "temperature_min"]
    _, gap = check_generated({"temperature_min": 20, "temperature_max": 22}, None)
    assert gap == ["temperature_max"]


async def test_generated_profile_waits_for_acceptance(
    hass: HomeAssistant, make_entry: Callable[..., MockConfigEntry]
) -> None:
    entry = make_entry(
        plant_subentry(
            "Elephant ear", species_id=None, scientific_name="Alocasia amazonica", subentry_id="p1"
        ),
        options=AI,
    )
    await setup(hass, entry)
    manager = entry.runtime_data.manager
    manager.knowledge.async_put(
        "alocasia amazonica", {"openplantbook": {"min_temp": 16, "max_temp": 32}}
    )
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "p1"), entry.entry_id)
    generated = {
        "watering_style": "keep_moist",
        "overwatering_sensitivity": "high",
        "air_humidity_min": 60,
        "temperature_min": 18,
        "temperature_max": 29,
        "dormancy_months": [],
        "dormancy_reduce_watering": False,
        "dormancy_no_fertilizing": True,
        "fertilizing_months": [4, 5, 6, 7, 8],
        "fertilizing_interval_days": 21,
        "repot_interval_months": 24,
        "toxic_to_pets": True,
        "base_drying_days": 6,
        "rationale": "Tropical aroid.",
    }
    with patch(TARGET, AsyncMock(return_value=_result(generated))):
        response = await hass.services.async_call(
            DOMAIN,
            "generate_profile",
            {"plant": device.id},
            blocking=True,
            return_response=True,  # type: ignore[union-attr]
        )
    assert response["flagged"] == [] and response["accepted"] is False  # type: ignore[index]
    before = manager.profile(manager.plant("p1"))
    assert before["watering_style"] == "top_dry"  # cautious default until accepted
    hass.config_entries.async_update_subentry(
        entry,
        entry.subentries["p1"],
        data=entry.subentries["p1"].data | {"external_accepted": True},
    )
    await hass.async_block_till_done()
    after = entry.runtime_data.manager.profile(entry.runtime_data.manager.plant("p1"))
    assert after["watering_style"] == "keep_moist" and after.origin("watering_style").value == "ai"
    assert after["temperature_min"] == 16  # OpenPlantbook's value wins for temperatures


def test_summary_puts_watering_first_at_the_same_severity() -> None:
    """Seen after installing v0.7.0: "check the soil" (older) came before "water"."""
    day = date(2026, 12, 2)
    check = TaskCandidate(
        "plant:a:check_soil:x", "a", TaskType.CHECK_SOIL, day - timedelta(days=2), Severity.WARNING
    )
    water = TaskCandidate("plant:b:water:x", "b", TaskType.WATER, day, Severity.WARNING)
    rotate = TaskCandidate("plant:c:rotate:x", "c", TaskType.ROTATE, day, Severity.WARNING)
    urgent = TaskCandidate("plant:d:repot:x", "d", TaskType.REPOT, day, Severity.CRITICAL)
    ordered = sorted([rotate, check, urgent, water], key=task_order)
    assert [t.task_type for t in ordered] == [
        TaskType.REPOT,  # critical first
        TaskType.WATER,
        TaskType.CHECK_SOIL,
        TaskType.ROTATE,
    ]


def test_summary_text_lists_watering_before_soil_checks(hass: HomeAssistant) -> None:
    today = dt_util.now().date()
    check = TaskCandidate(
        "plant:a:check_soil:x",
        "a",
        TaskType.CHECK_SOIL,
        today - timedelta(days=2),
        Severity.WARNING,
    )
    water = TaskCandidate("plant:b:water:x", "b", TaskType.WATER, today, Severity.WARNING)
    manager = SimpleNamespace(
        visible_tasks=lambda: [check, water],
        plants=lambda: {
            "a": SimpleNamespace(name="Fig", custom_name=None),
            "b": SimpleNamespace(name="Lily", custom_name=None),
        },
        coordinators={},
    )
    labels = {
        "component.soil_mate.selector.task_type.options.water": "Water",
        "component.soil_mate.selector.task_type.options.check_soil": "Check the soil",
    }
    lines = summary_lines(hass, manager, labels, "en")  # type: ignore[arg-type]
    assert summary_text(lines) == "Water: Lily. Check the soil: Fig."
