"""Repairs issue: a soil sensor shared by plants (Soil Mate's own configuration, D-074)."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN
from .core.assignments import shared_soil_sensors
from .manager import SoilMateManager

ISSUE_SHARED = "shared_soil_sensor"
# Reported until 0.7; removed by D-074. Old issues are cleared on setup.
ISSUE_UNASSIGNED = "unassigned_soil_sensors"


@callback
def async_check_issues(hass: HomeAssistant, manager: SoilMateManager) -> None:
    """Create or clear issues. Called after every setup (plants changed → reload)."""
    entry = manager.entry
    active = {pid: p for pid, p in manager.plants().items() if not p.archived}
    registry = ir.async_get(hass)

    shared = shared_soil_sensors({pid: p.sensors for pid, p in active.items()})
    wanted: set[str] = set()
    for entity_id, plant_ids in shared.items():
        issue_id = f"{ISSUE_SHARED}_{entity_id}"
        wanted.add(issue_id)
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            config_entry_id=entry.entry_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_SHARED,
            translation_placeholders={
                "entity": entity_id,
                "plants": ", ".join(active[p].name for p in plant_ids),
            },
        )

    for (domain, issue_id), _issue in list(registry.issues.items()):
        if (
            domain == DOMAIN
            and issue_id not in wanted
            and issue_id.startswith((ISSUE_SHARED, ISSUE_UNASSIGNED))
        ):
            ir.async_delete_issue(hass, DOMAIN, issue_id)
