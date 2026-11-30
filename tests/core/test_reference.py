"""Detection on the owner-confirmed reference set (brief §13)."""

from __future__ import annotations

from tools.backtest import detection_score


def test_detection_meets_acceptance_on_reference_set() -> None:
    score = detection_score()
    assert score is not None
    total = sum(s["waterings"] for s in score.values())
    detected = sum(s["detected"] for s in score.values())
    assert detected / total >= 0.95
    owner = sum(s["owner_logged"] for s in score.values())
    owner_detected = sum(s["owner_logged_detected"] for s in score.values())
    assert owner_detected / owner >= 0.95  # the independent part of the reference
    assert all(s["false_per_month"] <= 1.0 for s in score.values())
