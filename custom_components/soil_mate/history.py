"""Hourly soil moisture history from the recorder's long-term statistics (read only).

Long-term statistics keep hourly mean/min/max for sensors with a ``state_class`` for months, while
raw states are purged after ~10 days. Queries run in the recorder's executor, never in the loop.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.core import HomeAssistant
from homeassistant.helpers.recorder import get_instance

from .core.detection import HourStat

_LOGGER = logging.getLogger(__name__)


async def async_hourly(
    hass: HomeAssistant, entity_id: str, start: datetime, end: datetime | None = None
) -> list[HourStat]:
    """Hourly statistics of ``entity_id`` from ``start``; empty without recorder or statistics."""
    if "recorder" not in hass.config.components:
        return []
    rows = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        start,
        end,
        {entity_id},
        "hour",
        None,
        {"mean", "min", "max"},
    )
    result: list[HourStat] = []
    for row in rows.get(entity_id, []):
        mean = row.get("mean")
        if mean is None:
            continue
        low = row.get("min")
        high = row.get("max")
        result.append(
            HourStat(
                datetime.fromtimestamp(row["start"], UTC),
                float(mean),
                float(low if low is not None else mean),
                float(high if high is not None else mean),
            )
        )
    _LOGGER.debug("%s: %d hourly statistics from %s", entity_id, len(result), start)
    return result
