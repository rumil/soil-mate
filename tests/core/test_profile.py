"""Profile schema, safety rules and layer resolution."""

import pytest

from custom_components.soil_mate.core.profile import (
    DEFAULT_VALUES,
    Layer,
    Origin,
    ProfileError,
    Sensitivity,
    WateringStyle,
    default_profile,
    normalize,
    resolve,
    validate_overrides,
)


def test_default_profile_is_cautious_and_marked_default() -> None:
    profile = default_profile()
    assert profile.watering_style is WateringStyle.TOP_DRY
    assert profile.sensitivity is Sensitivity.HIGH
    assert all(fv.origin is Origin.DEFAULT for fv in profile.fields.values())
    assert set(profile.fields) == set(DEFAULT_VALUES)


def test_layers_apply_in_order_with_provenance() -> None:
    library = Layer(
        Origin.LIBRARY,
        {"watering_style": "keep_moist", "temperature_min": 16},
        refs={"temperature_min": ["x"]},
    )
    user = Layer(Origin.USER, {"temperature_min": 18})
    profile = resolve([library, user], species_id="s")
    assert profile.watering_style is WateringStyle.KEEP_MOIST
    assert profile.origin("watering_style") is Origin.LIBRARY
    assert profile["temperature_min"] == 18
    assert profile.origin("temperature_min") is Origin.USER
    assert profile.fields["temperature_min"].refs == ()
    assert profile.origin("air_humidity_min") is Origin.DEFAULT


def test_invalid_layer_values_are_ignored() -> None:
    bad = Layer(
        Origin.AI,
        {"air_humidity_min": 150, "watering_style": "flood", "unknown": 1, "temperature_max": 16},
    )
    profile = resolve([bad])
    assert profile["air_humidity_min"] == DEFAULT_VALUES["air_humidity_min"]
    assert profile.watering_style is WateringStyle.TOP_DRY
    # 16 °C would be closer than 5 °C to the default minimum of 15 °C.
    assert profile["temperature_max"] == DEFAULT_VALUES["temperature_max"]


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("air_humidity_min", -1),
        ("air_humidity_min", True),
        ("air_humidity_min", "40"),
        ("dormancy_months", [0, 13]),
        ("dormancy_months", "nov"),
        ("dormancy_reduce_watering", 1),
        ("watering_style", None),
        ("nope", 1),
    ],
)
def test_normalize_rejects(name: str, value: object) -> None:
    with pytest.raises(ProfileError):
        normalize(name, value)


def test_normalize_coerces() -> None:
    assert normalize("dormancy_months", [2, 1, 1]) == [1, 2]
    assert normalize("fertilizing_interval_days", 13.6) == 14
    assert normalize("toxic_to_pets", None) is None
    assert normalize("overwatering_sensitivity", "low") is Sensitivity.LOW


def test_validate_overrides_checks_against_base() -> None:
    base = default_profile()
    assert validate_overrides({"temperature_min": 10}, base) == {"temperature_min": 10}
    with pytest.raises(ProfileError) as err:
        validate_overrides({"temperature_min": 26}, base)
    assert err.value.field_name == "temperature_max"


def test_as_dict_is_plain() -> None:
    data = resolve(
        [Layer(Origin.LIBRARY, {"watering_style": "mostly_dry"})], scientific_name="X"
    ).as_dict()
    assert data["fields"]["watering_style"] == {
        "value": "mostly_dry",
        "origin": "library",
        "refs": [],
    }
    assert data["scientific_name"] == "X"


def test_dormancy() -> None:
    profile = default_profile()
    assert profile.in_dormancy(12)
    assert not profile.in_dormancy(6)
