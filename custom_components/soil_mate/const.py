"""Constants for the Soil Mate integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "soil_mate"
SUBENTRY_PLANT: Final = "plant"

# Plant subentry data
CONF_SPECIES_ID: Final = "species_id"
CONF_SCIENTIFIC_NAME: Final = "scientific_name"
CONF_GBIF_KEY: Final = "gbif_key"
CONF_SENSORS: Final = "sensors"
CONF_AREA_ID: Final = "area_id"  # removed in 1.4 (D-091); kept for the migration
# The area given to a new plant's device when it is created; Soil Mate itself never uses it (D-097).
CONF_DEVICE_AREA: Final = "device_area"
CONF_ARCHIVED: Final = "archived"
CONF_OVERRIDES: Final = "overrides"
CONF_MANUAL_THRESHOLD: Final = "manual_threshold"
CONF_SAFETY_FLOOR: Final = "water_now_below"
CONF_EXTERNAL_ACCEPTED: Final = "external_accepted"
# Routine tasks (brief 6.5, 6.7); 0 days = off
CONF_FERTILIZING_MODE: Final = "fertilizing_mode"
CONF_FERTILIZING_DAYS: Final = "fertilizing_days"
CONF_REPOT_MONTHS: Final = "repot_months"
CONF_ROTATE_DAYS: Final = "rotate_days"
CONF_CLEAN_DAYS: Final = "clean_days"
CONF_CUSTOM_NAME: Final = "custom_task_name"
CONF_CUSTOM_DAYS: Final = "custom_task_days"
CONF_PAUSE_IN_REST: Final = "pause_in_rest"
CONF_AIR_WARNINGS: Final = "air_warnings"
CONF_PHOTO: Final = "photo"  # per plant; CONF_PHOTOS is the global switch (D-077)
# Pot data for plants without a sensor (D-047); all optional
CONF_POT_DIAMETER: Final = "pot_diameter_cm"
CONF_POT_HEIGHT: Final = "pot_height_cm"
CONF_POT_MATERIAL: Final = "pot_material"
CONF_POT_SUBSTRATE: Final = "pot_substrate"
CONF_POT_LIGHT: Final = "pot_light"

# Global options
CONF_OPB_CLIENT_ID: Final = "openplantbook_client_id"
CONF_OPB_CLIENT_SECRET: Final = "openplantbook_client_secret"  # noqa: S105 - option key
CONF_CALENDAR_DAYS: Final = "calendar_days"
CONF_TASK_LANGUAGE: Final = "task_language"
CONF_ROUTINE_TASKS: Final = "routine_tasks"  # global switch; CONF_AIR_WARNINGS is both
CONF_ANOMALIES: Final = "anomalies"  # enabled anomaly types (global)
CONF_PHOTOS: Final = "photos"  # species photos from Wikidata/Commons (D-076)
CONF_AI_TASK: Final = "ai_task_entity"  # optional AI Task entity (summary, profiles)
CONF_SUMMARY_TIME: Final = "summary_time"  # optional daily summary time "HH:MM:SS"
CONF_SUMMARY_AI: Final = "summary_ai"  # let AI reword the summary line by line (D-062)
CONF_ANOMALY_WARNINGS: Final = "anomaly_warnings"  # per plant
CONF_HUMIDIFIER: Final = "humidifier"  # per plant: dry-air advice uses a humidifier (D-060)
EVENT_ANOMALY: Final = "soil_mate_anomaly"
EVENT_TASK_DUE: Final = "soil_mate_task_due"
ANNOUNCE_RETENTION_DAYS: Final = 60

DEFAULT_CALENDAR_DAYS: Final = 14
# Language of generated task texts (cards, notifications, calendar). Shared by all users of the
# instance, so it is an option rather than each user's UI language.
LANGUAGE_SYSTEM: Final = "system"
TASK_LANGUAGES: Final = (LANGUAGE_SYSTEM, "en", "pl")
UPCOMING_DAYS: Final = 7  # "tasks upcoming" sensor
# History read at startup to calibrate pots (recorder keeps raw states only ~10 days).
BOOTSTRAP: Final = timedelta(days=120)
HISTORY_OVERLAP: Final = timedelta(hours=6)  # re-read on refresh (late statistics)
AIR_HISTORY: Final = timedelta(days=8)  # 7-day averages plus a margin
UPDATE_INTERVAL: Final = timedelta(minutes=30)
REFRESH_COOLDOWN_S: Final = 90
# After a start, sensors restore their values a moment later: an old hourly level standing in
# for a sensor that has not reported yet is not silence until this has passed (D-058).
STARTUP_GRACE: Final = timedelta(minutes=10)
SAVE_DELAY_S: Final = 1
PHOTO_RETRY: Final = timedelta(hours=6)  # missing photos are looked up again this often
KNOWLEDGE_MAX_AGE: Final = timedelta(days=90)

EVENT_RECORDED: Final = f"{DOMAIN}_event_recorded"

# Integrations whose sensors mirror another device's readings; never suggested as a plant's sensors.
MIRRORING_PLATFORMS: Final = frozenset(
    {
        DOMAIN,
        "plant",
        "template",
        "group",
        "min_max",
        "filter",
        "statistics",
        "derivative",
        "utility_meter",
    }
)
