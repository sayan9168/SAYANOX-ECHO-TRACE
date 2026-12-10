from datetime import datetime, timedelta, timezone

import pytest

from echotrace.analysis import estimate_rate_deficit


def event(source, event_type, timestamp):
    return {"source": source, "event_type": event_type, "timestamp": timestamp}


def hourly_events(source, event_type, start, count, span_hours=1):
    start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
    step = timedelta(seconds=span_hours * 3600 / max(count, 1))
    return [
        event(source, event_type, (start_dt + step * index).isoformat().replace("+00:00", "Z"))
        for index in range(count)
    ]


def test_estimator_scales_different_baseline_durations_and_reports_volume_gap():
    events = []
    events.extend(hourly_events("host-1", "file.write", "2026-01-01T00:00:00Z", 10, 1))
    events.extend(hourly_events("host-1", "file.write", "2026-01-01T01:00:00Z", 40, 2))
    events.extend(hourly_events("host-1", "file.write", "2026-01-01T03:00:00Z", 20, 2))
    # Unrequested categories and sources must not affect the estimate.
    events.append(event("host-2", "file.write", "2026-01-01T04:00:00Z"))
    events.append(event("host-1", "file.read", "2026-01-01T04:00:00Z"))

    estimate = estimate_rate_deficit(
        events,
        expected_sources=["host-1"],
        event_types=["FILE.WRITE"],
        baseline_windows=[
            ("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z"),
            ("2026-01-01T01:00:00Z", "2026-01-01T03:00:00Z"),
        ],
        analysis_window=("2026-01-01T03:00:00Z", "2026-01-01T05:00:00Z"),
    )[0]

    assert estimate.baseline_rates_per_hour == (10.0, 20.0)
    assert estimate.expected_rate_per_hour == 15.0
    assert estimate.expected_count == 30.0
    assert estimate.observed_count == 20
    assert estimate.estimated_deficit_count == 10.0
    assert estimate.deficit_fraction == pytest.approx(1 / 3)
    assert estimate.estimable
    assert estimate.to_dict()["baseline_windows"] == 2


def test_zero_baseline_and_offline_source_are_not_given_fake_estimates():
    result = estimate_rate_deficit(
        [],
        expected_sources=["host-offline"],
        event_types=["telemetry.heartbeat"],
        baseline_windows=[("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z")],
        analysis_window=("2026-01-01T01:00:00Z", "2026-01-01T02:00:00Z"),
    )[0]

    assert not result.estimable
    assert result.expected_count is None
    assert result.estimated_deficit_count is None
    assert result.deficit_fraction is None
    assert "zero" in result.reason


def test_high_target_volume_has_zero_deficit():
    events = hourly_events("host-1", "file.write", "2026-01-01T00:00:00Z", 5)
    events.extend(hourly_events("host-1", "file.write", "2026-01-01T01:00:00Z", 8))
    result = estimate_rate_deficit(
        events,
        expected_sources=["host-1"],
        event_types=["file.write"],
        baseline_windows=[("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z")],
        analysis_window=("2026-01-01T01:00:00Z", "2026-01-01T02:00:00Z"),
    )[0]
    assert result.estimated_deficit_count == 0.0
    assert result.deficit_fraction == 0.0


def test_overlapping_baseline_windows_are_rejected():
    with pytest.raises(ValueError, match="must not overlap"):
        estimate_rate_deficit(
            [],
            expected_sources=["host-1"],
            event_types=["file.write"],
            baseline_windows=[
                ("2026-01-01T00:00:00Z", "2026-01-01T02:00:00Z"),
                ("2026-01-01T01:00:00Z", "2026-01-01T03:00:00Z"),
            ],
            analysis_window=("2026-01-01T03:00:00Z", "2026-01-01T04:00:00Z"),
        )


def test_bootstrap_intervals_are_seeded_descriptive_and_cover_baseline_variability():
    events = []
    events.extend(hourly_events("host-1", "file.write", "2026-01-01T00:00:00Z", 10, 1))
    events.extend(hourly_events("host-1", "file.write", "2026-01-01T01:00:00Z", 40, 2))
    events.extend(hourly_events("host-1", "file.write", "2026-01-01T03:00:00Z", 20, 2))
    options = {
        "expected_sources": ["host-1"],
        "event_types": ["file.write"],
        "baseline_windows": [
            ("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z"),
            ("2026-01-01T01:00:00Z", "2026-01-01T03:00:00Z"),
        ],
        "analysis_window": ("2026-01-01T03:00:00Z", "2026-01-01T05:00:00Z"),
        "bootstrap_runs": 500,
        "seed": 17,
    }
    first = estimate_rate_deficit(events, **options)[0]
    second = estimate_rate_deficit(events, **options)[0]

    assert first == second
    assert first.bootstrap_runs == 500
    assert first.baseline_rate_bootstrap_interval is not None
    lower_rate, upper_rate = first.baseline_rate_bootstrap_interval
    assert 10.0 <= lower_rate <= 15.0 <= upper_rate <= 20.0
    assert first.expected_count_bootstrap_interval == (lower_rate * 2, upper_rate * 2)
    assert first.deficit_count_bootstrap_interval is not None
    assert "not a confidence or prediction interval" in first.uncertainty_note


def test_bootstrap_disabled_or_single_window_reports_no_interval():
    events = hourly_events("host-1", "file.write", "2026-01-01T00:00:00Z", 5)
    shared = {
        "events": events,
        "expected_sources": ["host-1"],
        "event_types": ["file.write"],
        "analysis_window": ("2026-01-01T01:00:00Z", "2026-01-01T02:00:00Z"),
    }
    one_window = estimate_rate_deficit(
        shared["events"],
        expected_sources=shared["expected_sources"],
        event_types=shared["event_types"],
        analysis_window=shared["analysis_window"],
        baseline_windows=[("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z")],
    )[0]
    assert one_window.bootstrap_runs == 0
    assert one_window.baseline_rate_bootstrap_interval is None
    disabled = estimate_rate_deficit(
        shared["events"],
        expected_sources=shared["expected_sources"],
        event_types=shared["event_types"],
        analysis_window=shared["analysis_window"],
        baseline_windows=[
            ("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z"),
            ("2026-01-01T02:00:00Z", "2026-01-01T03:00:00Z"),
        ],
        bootstrap_runs=0,
    )[0]
    assert disabled.baseline_rate_bootstrap_interval is None
    assert "disabled" in disabled.uncertainty_note


def test_invalid_bootstrap_configuration_is_rejected():
    with pytest.raises(ValueError, match="bootstrap_runs"):
        estimate_rate_deficit(
            [],
            expected_sources=["host-1"],
            event_types=["file.write"],
            baseline_windows=[("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z")],
            analysis_window=("2026-01-01T01:00:00Z", "2026-01-01T02:00:00Z"),
            bootstrap_runs=-1,
        )
    with pytest.raises(ValueError, match="seed must"):
        estimate_rate_deficit(
            [],
            expected_sources=["host-1"],
            event_types=["file.write"],
            baseline_windows=[("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z")],
            analysis_window=("2026-01-01T01:00:00Z", "2026-01-01T02:00:00Z"),
            seed=True,
        )


def test_baseline_must_not_overlap_analysis_window():
    with pytest.raises(ValueError, match="analysis_window must not overlap"):
        estimate_rate_deficit(
            [],
            expected_sources=["host-1"],
            event_types=["file.write"],
            baseline_windows=[("2026-01-01T00:00:00Z", "2026-01-01T02:00:00Z")],
            analysis_window=("2026-01-01T01:00:00Z", "2026-01-01T03:00:00Z"),
        )
