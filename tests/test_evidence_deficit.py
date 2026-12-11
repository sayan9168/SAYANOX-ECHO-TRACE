from dataclasses import replace

import pytest

from echotrace.analysis import aggregate_evidence_deficit, estimate_rate_deficit


BASELINES = [
    ("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z"),
    ("2026-01-01T01:00:00Z", "2026-01-01T02:00:00Z"),
]


def estimates():
    events = [
        {"source": "host-a", "event_type": "file.write", "timestamp": f"2026-01-01T00:{minute:02d}:00Z"}
        for minute in (0, 10, 20, 30)
    ] + [
        {"source": "host-b", "event_type": "network.connect", "timestamp": f"2026-01-01T01:{minute:02d}:00Z"}
        for minute in (0, 10, 20, 30)
    ]
    return estimate_rate_deficit(
        events,
        expected_sources=["host-a", "host-b"],
        event_types=["file.write", "network.connect"],
        baseline_windows=BASELINES,
        analysis_window=("2026-01-01T02:00:00Z", "2026-01-01T03:00:00Z"),
        bootstrap_runs=0,
    )


def test_aggregate_is_complete_and_sums_only_selected_estimable_streams():
    result = aggregate_evidence_deficit(estimates())
    assert result.complete is False
    assert result.stream_count == 4
    assert result.estimable_stream_count == 2
    assert result.expected_count is None
    assert result.estimated_shortfall_count is None
    assert result.to_dict()["interpretation"].startswith("Experimental aggregate")


def test_aggregate_computes_shortfall_fraction_when_all_streams_estimable():
    original = estimates()
    complete = [replace(item, expected_count=10.0, estimated_deficit_count=2.0, estimable=True) for item in original[:2]]
    result = aggregate_evidence_deficit(complete)
    assert result.complete
    assert result.expected_count == 20.0
    assert result.observed_count == sum(item.observed_count for item in complete)
    assert result.estimated_shortfall_count == 4.0
    assert result.deficit_fraction == 0.2


def test_aggregate_rejects_empty_duplicates_and_malformed_values():
    with pytest.raises(ValueError, match="at least one"):
        aggregate_evidence_deficit([])
    first = estimates()[0]
    with pytest.raises(ValueError, match="duplicate"):
        aggregate_evidence_deficit([first, first])
    with pytest.raises(ValueError, match="finite non-negative"):
        aggregate_evidence_deficit([replace(first, expected_count=float("nan"), estimable=True)])
