"""Species care profile: schema, field provenance, safety rules and layer resolution.

A profile is qualitative and species-level; it never contains sensor percentages. Each field
carries its origin so the user can see where a value came from (brief section 5).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final


class WateringStyle(StrEnum):
    """How dry the root ball may get before watering."""

    KEEP_MOIST = "keep_moist"
    TOP_DRY = "top_dry"
    MOSTLY_DRY = "mostly_dry"


class Sensitivity(StrEnum):
    """Sensitivity to overwatering."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Origin(StrEnum):
    """Where a profile field value came from."""

    DEFAULT = "default"
    LIBRARY = "library"
    OPENPLANTBOOK = "openplantbook"
    AI = "ai"
    USER = "user"


@dataclass(frozen=True, slots=True)
class FieldValue:
    """One profile value with provenance."""

    value: Any
    origin: Origin
    refs: tuple[str, ...] = ()
    note: str | None = None


@dataclass(frozen=True, slots=True)
class Rule:
    """Allowed values of a field, enforced in code."""

    kind: str  # "enum", "int", "bool", "months", "optional_bool"
    low: float | None = None
    high: float | None = None
    choices: tuple[str, ...] = ()
    nullable: bool = False


MONTHS: Final = range(1, 13)

RULES: Final[Mapping[str, Rule]] = {
    "watering_style": Rule("enum", choices=tuple(WateringStyle)),
    "overwatering_sensitivity": Rule("enum", choices=tuple(Sensitivity)),
    "air_humidity_min": Rule("int", 0, 90),
    "temperature_min": Rule("int", 0, 30),
    "temperature_max": Rule("int", 15, 45),
    "dormancy_months": Rule("months"),
    "dormancy_reduce_watering": Rule("bool"),
    "dormancy_no_fertilizing": Rule("bool"),
    "fertilizing_months": Rule("months"),
    "fertilizing_interval_days": Rule("int", 7, 180),
    "repot_interval_months": Rule("int", 6, 120),
    "toxic_to_pets": Rule("optional_bool", nullable=True),
    # Leaves may be rinsed or wiped with water (false: hairy leaves that spot or rot, D-060).
    "wet_leaves_ok": Rule("bool"),
    # Days from watering until the soil is "dry" for the watering style in a typical pot
    # (about 15 cm, heated room). Starting point for plants without a sensor (D-047).
    "base_drying_days": Rule("int", 2, 60),
}
FIELDS: Final = tuple(RULES)

# Minimum distance between paired min/max values (°C).
MIN_TEMPERATURE_GAP: Final = 5

# Cautious profile used when nothing better is known or a generated profile is not yet accepted.
DEFAULT_VALUES: Final[Mapping[str, Any]] = {
    "watering_style": WateringStyle.TOP_DRY,
    "overwatering_sensitivity": Sensitivity.HIGH,
    "air_humidity_min": 40,
    "temperature_min": 15,
    "temperature_max": 28,
    "dormancy_months": [11, 12, 1, 2],
    "dormancy_reduce_watering": True,
    "dormancy_no_fertilizing": True,
    "fertilizing_months": [3, 4, 5, 6, 7, 8, 9],
    "fertilizing_interval_days": 30,
    "repot_interval_months": 24,
    "toxic_to_pets": None,
    "wet_leaves_ok": True,
    "base_drying_days": 7,
}


class ProfileError(ValueError):
    """A profile value breaks a safety rule."""

    def __init__(self, field_name: str, reason: str) -> None:
        super().__init__(f"{field_name}: {reason}")
        self.field_name = field_name
        self.reason = reason


def normalize(name: str, value: Any) -> Any:  # noqa: PLR0912 - one branch per rule kind
    """Return ``value`` coerced to the field's type, or raise ``ProfileError``."""
    rule = RULES.get(name)
    if rule is None:
        raise ProfileError(name, "unknown field")
    if value is None:
        if rule.nullable:
            return None
        raise ProfileError(name, "value required")
    match rule.kind:
        case "enum":
            if str(value) not in rule.choices:
                raise ProfileError(name, f"must be one of {', '.join(rule.choices)}")
            return WateringStyle(value) if name == "watering_style" else Sensitivity(value)
        case "int":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ProfileError(name, "must be a number")
            number = round(value)
            if rule.low is not None and number < rule.low:
                raise ProfileError(name, f"must be at least {rule.low:g}")
            if rule.high is not None and number > rule.high:
                raise ProfileError(name, f"must be at most {rule.high:g}")
            return number
        case "bool" | "optional_bool":
            if not isinstance(value, bool):
                raise ProfileError(name, "must be true or false")
            return value
        case "months":
            if not isinstance(value, Sequence) or isinstance(value, str):
                raise ProfileError(name, "must be a list of months")
            months = sorted({int(m) for m in value})
            if any(m not in MONTHS for m in months):
                raise ProfileError(name, "months must be 1-12")
            return months
    raise ProfileError(name, f"unsupported rule {rule.kind}")  # pragma: no cover


@dataclass(frozen=True, slots=True)
class CareProfile:
    """Resolved profile: every field present, each with provenance."""

    fields: Mapping[str, FieldValue]
    species_id: str | None = None
    scientific_name: str | None = None
    verified: bool = True
    sources: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    rationale: str | None = None

    def __getitem__(self, name: str) -> Any:
        return self.fields[name].value

    def origin(self, name: str) -> Origin:
        return self.fields[name].origin

    @property
    def watering_style(self) -> WateringStyle:
        return WateringStyle(self["watering_style"])

    @property
    def sensitivity(self) -> Sensitivity:
        return Sensitivity(self["overwatering_sensitivity"])

    def in_dormancy(self, month: int) -> bool:
        return month in self["dormancy_months"]

    def as_dict(self) -> dict[str, Any]:
        """Plain dict for diagnostics, services and the LLM API."""
        return {
            "species_id": self.species_id,
            "scientific_name": self.scientific_name,
            "verified": self.verified,
            "fields": {
                name: {"value": _plain(fv.value), "origin": fv.origin.value, "refs": list(fv.refs)}
                for name, fv in self.fields.items()
            },
            "sources": {k: dict(v) for k, v in self.sources.items()},
        }


def _plain(value: Any) -> Any:
    return value.value if isinstance(value, StrEnum) else value


def check_consistency(values: Mapping[str, Any]) -> None:
    """Cross-field rules. Raises ``ProfileError``."""
    low, high = values.get("temperature_min"), values.get("temperature_max")
    if low is not None and high is not None and high - low < MIN_TEMPERATURE_GAP:
        raise ProfileError(
            "temperature_max", f"must be at least {MIN_TEMPERATURE_GAP} °C above temperature_min"
        )


@dataclass(frozen=True, slots=True)
class Layer:
    """One source of values, applied in order (later layers win)."""

    origin: Origin
    values: Mapping[str, Any]
    refs: Mapping[str, Sequence[str]] = field(default_factory=dict)
    notes: Mapping[str, str] = field(default_factory=dict)


def default_profile() -> CareProfile:
    return resolve([])


def resolve(
    layers: Sequence[Layer],
    *,
    species_id: str | None = None,
    scientific_name: str | None = None,
    verified: bool = True,
    sources: Mapping[str, Mapping[str, str]] | None = None,
    rationale: str | None = None,
) -> CareProfile:
    """Merge default → layers. Invalid values in a layer are ignored (the previous value stays).

    A layer whose values break a cross-field rule is dropped field by field: the offending field
    keeps its earlier value, so a bad override can never produce an unsafe profile.
    """
    fields: dict[str, FieldValue] = {
        name: FieldValue(normalize(name, value), Origin.DEFAULT)
        for name, value in DEFAULT_VALUES.items()
    }
    for layer in layers:
        for name, raw in layer.values.items():
            if name not in RULES:
                continue
            try:
                value = normalize(name, raw)
            except ProfileError:
                continue
            candidate = {k: v.value for k, v in fields.items()} | {name: value}
            try:
                check_consistency(candidate)
            except ProfileError:
                continue
            fields[name] = FieldValue(
                value, layer.origin, tuple(layer.refs.get(name, ())), layer.notes.get(name)
            )
    return CareProfile(
        fields=fields,
        species_id=species_id,
        scientific_name=scientific_name,
        verified=verified,
        sources=sources or {},
        rationale=rationale,
    )


def validate_overrides(values: Mapping[str, Any], base: CareProfile) -> dict[str, Any]:
    """Validate user overrides against the rules and the base profile. Raises ``ProfileError``."""
    clean = {name: normalize(name, value) for name, value in values.items()}
    check_consistency({k: v.value for k, v in base.fields.items()} | clean)
    return clean
