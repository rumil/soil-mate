"""Needs-attention binary sensor per plant, with the plant's open tasks and their buttons."""

from __future__ import annotations

from typing import Any, Final

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SoilMateConfigEntry
from .coordinator import PlantCoordinator
from .entity import PlantEntity
from .texts import task_action, task_buttons, task_why

# Flat attributes for the first tasks, for cards that cannot index a list (D-096).
FLAT_TASKS: Final = 3

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoilMateConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    for plant_id, coordinator in entry.runtime_data.manager.coordinators.items():
        async_add_entities([NeedsAttention(coordinator)], config_subentry_id=plant_id)


class NeedsAttention(PlantEntity, BinarySensorEntity):
    """On exactly while the plant has an open task (D-092). Its attributes list those tasks in
    the task language with the same buttons as the cards, so any dashboard can show them and
    press a button with ``soil_mate.press_task_button`` (D-096)."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _unrecorded_attributes = frozenset(
        {"task_count", "tasks"}
        | {f"task_{n}_{part}" for n in range(1, FLAT_TASKS + 1) for part in ("action", "why")}
        | {f"task_{n}_button_{b}" for n in range(1, FLAT_TASKS + 1) for b in (1, 2)}
    )

    def __init__(self, coordinator: PlantCoordinator) -> None:
        super().__init__(coordinator, "needs_attention")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.result.needs_attention

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        manager = self.coordinator.manager
        labels = manager.labels
        plant_id = self.coordinator.plant_id
        tasks: list[dict[str, Any]] = [
            {
                "key": task.key,
                "type": task.task_type.value,
                "action": task_action(labels, manager, task),
                "why": task_why(labels, task, manager),
                "buttons": [
                    {"action": b["action"], "label": b["label"]} for b in task_buttons(labels, task)
                ],
            }
            for task in manager.visible_tasks()
            if task.plant_id == plant_id
        ]
        attrs: dict[str, Any] = {"task_count": len(tasks), "tasks": tasks}
        for n in range(1, FLAT_TASKS + 1):
            task: dict[str, Any] = tasks[n - 1] if n <= len(tasks) else {}
            buttons: list[dict[str, str]] = task.get("buttons", [])
            attrs[f"task_{n}_action"] = task.get("action")
            attrs[f"task_{n}_why"] = task.get("why")
            for b in (1, 2, 3):
                attrs[f"task_{n}_button_{b}"] = (
                    buttons[b - 1]["label"] if len(buttons) >= b else None
                )
        return attrs
