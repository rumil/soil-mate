"""LLM API "Soil Mate" for Assist (brief 9.1).

Users enable it in their conversation agent's options. Tools: plant status, tasks today and in the
next days, and recording care ("I watered the fig"). Descriptions tell the model to answer briefly,
only about what needs action, and to add no general advice; the data is already in the user's
language. Recording keeps the user_id of the conversation.
"""

from __future__ import annotations

from typing import Any

import probatio
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import llm

from .const import DOMAIN
from .core.events import EventSource, EventType
from .core.manual import CheckAnswer
from .manager import SoilMateManager
from .overview import async_labels, match_plants, overview

API_ID = DOMAIN
API_PROMPT = (
    "You can read and update the user's house plants with the Soil Mate tools. Use them for any "
    "question about plants, watering, fertilizing or plant care tasks. Answer briefly and "
    "conversationally in the user's language. Mention only plants and actions the tools return "
    "as needing action; if nothing needs doing, say so in one short sentence. Do not add general "
    "care advice and never invent values or dates."
)
ACTIONS = {
    "watering": EventType.WATERING,
    "fertilizing": EventType.FERTILIZING,
    "misting": EventType.MISTING,
    "cleaning": EventType.CLEANING,
    "repotting": EventType.REPOTTING,
    "pruning": EventType.PRUNING,
    "rotating": EventType.ROTATING,
}
CHECKS = {"soil_dry_watered": CheckAnswer.DRY, "soil_still_moist": CheckAnswer.MOIST}


def _manager(hass: HomeAssistant) -> SoilMateManager | None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data.manager if entries else None


async def _language(
    hass: HomeAssistant, llm_context: llm.LLMContext, manager: SoilMateManager
) -> str:
    return llm_context.language or manager.task_language


def _error(message: str, **extra: Any) -> llm.ToolResult:
    return llm.ToolResult(data={"error": message, **extra}, error=True)


class PlantStatusTool(llm.Tool):
    name = "soil_mate_plant_status"
    description = (
        "Current state of the house plants and what needs doing now, e.g. 'do the plants need "
        "anything', 'should I water', 'how is the ficus'. Speak only about the 'actions' listed; "
        "if 'plants_needing_action' is empty, say briefly that all plants are fine."
    )
    parameters = probatio.Schema(
        {
            probatio.Optional(
                "plant", description="A plant's name, if the user asked about one"
            ): cv.string
        }
    )
    annotations = llm.ToolAnnotations(
        read_only=True, destructive=False, idempotent=True, open_world=False
    )
    integration = DOMAIN

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        manager = _manager(hass)
        if manager is None:
            return _error("Soil Mate is not loaded")
        only = None
        if query := tool_input.tool_args.get("plant"):
            only = match_plants(hass, manager, query)
            if not only:
                return _error(
                    "No plant with that name", plants=[p.name for p in manager.plants().values()]
                )
        labels = await async_labels(hass, await _language(hass, llm_context, manager))
        return llm.ToolResult(data=overview(hass, manager, labels, only=only))


class PlantTasksTool(llm.Tool):
    name = "soil_mate_plant_tasks"
    description = (
        "Plant care tasks for today and the coming days (watering forecasts, soil checks, "
        "fertilizing, repotting and other routines), e.g. 'what is there to do with the plants this "
        "week'. Read out only what is returned; forecasts carry a confidence."
    )
    parameters = probatio.Schema(
        {
            probatio.Optional("days", default=7): probatio.All(
                probatio.Coerce(int), probatio.Range(min=1, max=14)
            )
        }
    )
    annotations = llm.ToolAnnotations(
        read_only=True, destructive=False, idempotent=True, open_world=False
    )
    integration = DOMAIN

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        manager = _manager(hass)
        if manager is None:
            return _error("Soil Mate is not loaded")
        labels = await async_labels(hass, await _language(hass, llm_context, manager))
        days = int(tool_input.tool_args.get("days", 7))
        return llm.ToolResult(data=overview(hass, manager, labels, days=days))


class RecordCareTool(llm.Tool):
    name = "soil_mate_record_care"
    description = (
        "Record what the user did for a plant, e.g. 'I watered the ficus' (watering), 'I fed the "
        "pilea' (fertilizing). After checking the soil by touch use 'soil_dry_watered' (it was "
        "dry and was watered) or 'soil_still_moist' (not watered; Soil Mate asks again later). "
        "Confirm briefly."
    )
    parameters = probatio.Schema(
        {
            probatio.Required(
                "plant", description="The plant's name as the user said it"
            ): cv.string,
            probatio.Required("action"): probatio.In([*ACTIONS, *CHECKS]),
        }
    )
    annotations = llm.ToolAnnotations(
        read_only=False, destructive=False, idempotent=False, open_world=False
    )
    integration = DOMAIN

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        manager = _manager(hass)
        if manager is None:
            return _error("Soil Mate is not loaded")
        found = match_plants(hass, manager, tool_input.tool_args["plant"])
        names = manager.plants()
        if len(found) != 1:
            return _error(
                "Ask which plant" if found else "No plant with that name",
                plants=[names[p].name for p in (found or names)],
            )
        plant_id = found[0]
        action = tool_input.tool_args["action"]
        user_id = llm_context.context.user_id if llm_context.context else None
        if action in CHECKS:
            manager.async_record_check(
                plant_id, CHECKS[action], source=EventSource.ASSIST, user_id=user_id
            )
        else:
            manager.async_record_event(
                plant_id, ACTIONS[action], source=EventSource.ASSIST, user_id=user_id
            )
        return llm.ToolResult(data={"recorded": action, "plant": names[plant_id].name})


class SoilMateAPI(llm.API):
    """The tools above as one API, selectable in a conversation agent."""

    async def async_get_api_instance(self, llm_context: llm.LLMContext) -> llm.APIInstance:
        return llm.APIInstance(
            api=self,
            api_prompt=API_PROMPT,
            llm_context=llm_context,
            tools=[PlantStatusTool(), PlantTasksTool(), RecordCareTool()],
        )


def async_register(hass: HomeAssistant) -> Any:
    """Register the API; returns the function that unregisters it."""
    return llm.async_register_api(hass, SoilMateAPI(hass=hass, id=API_ID, name="Soil Mate"))
