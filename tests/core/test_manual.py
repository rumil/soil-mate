"""Plants without a soil sensor: estimated checks learned from answers (D-047)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.soil_mate.core.manual import (
    Check,
    CheckAnswer,
    Pot,
    Species,
    cycles,
    expected_days,
    next_check,
    pot_factor,
)
from custom_components.soil_mate.core.profile import WateringStyle
from custom_components.soil_mate.core.status import LearningStage, PlantStatus, manual_result
from custom_components.soil_mate.core.tasks import TaskType

T0 = datetime(2026, 6, 1, 9, tzinfo=UTC)
SPECIES = Species(8.0, WateringStyle.TOP_DRY, frozenset({11, 12, 1, 2}), True)


def days(n: float) -> timedelta:
    return timedelta(days=n)


def test_estimate_uses_species_season_and_pot() -> None:
    assert expected_days(SPECIES, Pot(), 6) == 8.0
    assert expected_days(SPECIES, Pot(), 12) == 12.0  # rest period dries slower
    small_clay = Pot(diameter_cm=10, height_cm=9, material="terracotta", light="bright")
    assert expected_days(SPECIES, small_clay, 6) == pytest.approx(
        8 * (90 / 210) ** 0.5 * 0.75 * 0.8
    )
    huge = Pot(diameter_cm=80, height_cm=80, substrate="peat", light="low")
    assert expected_days(SPECIES, huge, 6) == pytest.approx(8 * 2.0 * 1.25 * 1.3)
    assert Pot(material="unknown").factor() == 1.0


def test_first_check_is_early_and_moist_brings_the_next_closer() -> None:
    plan = next_check([T0], [], T0, SPECIES, Pot())
    assert plan.due == T0 + days(4)  # half of 8 days before anything was learned
    assert plan.learned_cycles == 0 and plan.earliest >= T0
    moist = [Check(T0 + days(4), CheckAnswer.MOIST)]
    after = next_check([T0], moist, T0, SPECIES, Pot())
    assert after.due == T0 + days(5.6)  # 20 % of the estimate later
    assert after.occurrence != plan.occurrence  # a new task after each answer


def test_learning_only_from_explicit_answers_with_bounded_steps() -> None:
    # The pot dries twice as fast as the estimate: dry found after 4 days (moist at 3).
    waterings, checks, start = [], [], T0
    for _ in range(4):
        waterings.append(start)
        checks += [
            Check(start + days(3), CheckAnswer.MOIST),
            Check(start + days(4), CheckAnswer.DRY),
        ]
        start += days(4)
    factor, learned = pot_factor(cycles(waterings, checks, T0)[:-1], SPECIES, Pot())
    assert learned == 4
    # Observed 3.5 of 8 days; the factor moves at most 30 % per cycle: 0.7, 0.49, 0.4375 (target).
    assert factor == pytest.approx(3.5 / 8)
    one, _ = pot_factor(cycles(waterings[:2], checks[:2], T0)[:-1], SPECIES, Pot())
    assert one == pytest.approx(0.7)
    # A watering without an answer, and a checked-off task, start cycles but teach nothing.
    silent = cycles([T0, T0 + days(5)], [Check(T0 + days(9), CheckAnswer.DONE)], T0)
    assert len(silent) == 3
    assert pot_factor(silent, SPECIES, Pot()) == (1.0, 0)


def test_manual_status_never_says_water() -> None:
    plan = next_check([T0], [], T0, SPECIES, Pot())
    before = manual_result("p1", T0 + days(1), plan)
    assert before.status is PlantStatus.OK and before.tasks == ()
    assert before.forecast is not None and before.forecast.method == "estimate"
    assert before.learning is LearningStage.LEARNING
    due = manual_result("p1", T0 + days(4), plan)
    assert due.status is PlantStatus.CHECK_SOIL
    (task,) = due.tasks
    assert task.task_type is TaskType.CHECK_SOIL and task.reasons == ("estimated_check",)
    assert manual_result("p1", T0, plan, archived=True).status is PlantStatus.ARCHIVED
