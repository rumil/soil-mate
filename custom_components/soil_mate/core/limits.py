"""Fixed limits per watering style, in % on the sensor (decisions D-025, D-035, D-036)."""

from __future__ import annotations

from typing import Final

from .profile import WateringStyle

# Cautious levels before a pot is calibrated: below them the task is "check the soil".
FALLBACK_CHECK_SOIL: Final = {
    WateringStyle.KEEP_MOIST: 25.0,
    WateringStyle.TOP_DRY: 20.0,
    WateringStyle.MOSTLY_DRY: 15.0,
}
# Absolute safety floor: soil that is dry in any pot. "Water now" even while learning; learned
# thresholds never go below it.
SAFETY_FLOOR: Final = {
    WateringStyle.KEEP_MOIST: 15.0,
    WateringStyle.TOP_DRY: 10.0,
    WateringStyle.MOSTLY_DRY: 5.0,
}
# Learned threshold = wet anchor x factor, never above the ceiling.
FACTOR: Final = {
    WateringStyle.KEEP_MOIST: 0.65,
    WateringStyle.TOP_DRY: 0.5,
    WateringStyle.MOSTLY_DRY: 0.3,
}
CEILING: Final = {
    WateringStyle.KEEP_MOIST: 35.0,
    WateringStyle.TOP_DRY: 30.0,
    WateringStyle.MOSTLY_DRY: 20.0,
}
