"""Learning one pot from its hourly history."""

from __future__ import annotations

from datetime import timedelta

from custom_components.soil_mate.core.forecast import Confidence
from custom_components.soil_mate.core.pot import ForecastTarget, analyze, detection_id
from custom_components.soil_mate.core.profile import WateringStyle
from tools.synthetic import Scenario, simulate

STYLE = WateringStyle.TOP_DRY


def test_calibrates_after_two_cycles_and_forecasts() -> None:
    curve = simulate(Scenario(seed=1, days=30))
    now = curve.hours[-1].start
    model = analyze("p", curve.hours, now, style=STYLE, waterings=[], known_ids=[])
    assert len(model.new_detections) == len(curve.truth)
    assert model.threshold is not None and model.anchor is not None
    assert model.threshold == max(10.0, min(30.0, model.anchor * 0.5))
    assert model.cycle_start == model.new_detections[-1].at
    assert model.forecast is not None and model.forecast.due > now
    # Too little history: still learning, no threshold and no forecast.
    early = curve.hours[: 24 * 9]
    young = analyze("p", early, early[-1].start, style=STYLE, waterings=[], known_ids=[])
    assert young.threshold is None
    # While learning the forecast aims at the check-soil level, always with low confidence.
    assert young.forecast is not None and young.forecast.confidence is Confidence.LOW
    assert young.forecast_target is ForecastTarget.CHECK_SOIL
    assert model.forecast_target is ForecastTarget.WATER
    assert analyze("p", [], now, style=STYLE, waterings=[], known_ids=[]).threshold is None


def test_recorded_and_deleted_waterings_are_not_detected_again() -> None:
    curve = simulate(Scenario(seed=1, days=30))
    now = curve.hours[-1].start
    first = analyze("p", curve.hours, now, style=STYLE, waterings=[], known_ids=[]).new_detections
    manual = [first[0].at + timedelta(hours=2)]  # the button press of the first watering
    deleted = [detection_id("p", first[1].at)]
    model = analyze("p", curve.hours, now, style=STYLE, waterings=manual, known_ids=deleted)
    assert [d.at for d in model.new_detections] == [d.at for d in first[2:]]


def test_reset_restarts_calibration() -> None:
    curve = simulate(Scenario(seed=1, days=30))
    now = curve.hours[-1].start
    model = analyze(
        "p",
        curve.hours,
        now,
        style=STYLE,
        waterings=[],
        known_ids=[],
        resets=[now - timedelta(days=2)],
    )
    assert model.threshold is None and model.forecast is None and model.cycle_start is None
    assert model.last_reset == now - timedelta(days=2)


def test_rate_is_known_also_below_the_threshold_and_manual_target_wins() -> None:
    curve = simulate(Scenario(seed=1, days=30))
    now = curve.hours[-1].start
    model = analyze("p", curve.hours, now, style=STYLE, waterings=[], known_ids=[])
    assert model.rate_per_day is not None and model.rate_per_day > 0
    # Manual threshold far above the reading: forecast says "now", the rate is still reported.
    manual = analyze("p", curve.hours, now, style=STYLE, waterings=[], known_ids=[], manual=90)
    assert manual.forecast is not None and manual.forecast.due == now
    assert manual.rate_per_day == model.rate_per_day
