import pytest

from echotrace.analysis import analyze_heartbeat_coverage


WINDOW_START = "2026-01-01T00:00:00Z"
WINDOW_END = "2026-01-01T00:05:00Z"


def heartbeat(source, timestamp):
    return {"source": source, "event_type": "telemetry.heartbeat", "timestamp": timestamp}


def test_heartbeat_coverage_counts_slots_and_compresses_missing_intervals():
    events = [
        heartbeat("host-1", "2026-01-01T00:00:15Z"),
        heartbeat("host-1", "2026-01-01T00:02:00Z"),
        heartbeat("host-1", "2026-01-01T00:02:10Z"),
        heartbeat("host-1", "2026-01-01T00:04:30Z"),
        heartbeat("host-1", "2026-01-01T00:05:00Z"),  # End is exclusive.
        heartbeat("other", "2026-01-01T00:00:05Z"),
    ]

    result = analyze_heartbeat_coverage(
        events,
        expected_sources=["host-1"],
        event_type="TELEMETRY.HEARTBEAT",
        window_start=WINDOW_START,
        window_end=WINDOW_END,
        interval_seconds=60,
    )[0]

    assert result.expected_slots == 5
    assert result.observed_slots == 3
    assert result.missing_slots == 2
    assert result.observed_events == 4
    assert result.coverage_fraction == pytest.approx(0.6)
    assert result.missing_intervals == (
        ("2026-01-01T00:01:00.000000Z", "2026-01-01T00:02:00.000000Z"),
        ("2026-01-01T00:03:00.000000Z", "2026-01-01T00:04:00.000000Z"),
    )
    assert result.to_dict()["events_beyond_first_per_slot"] == 1


def test_explicit_offline_source_is_reported_and_partial_slot_is_counted():
    result = analyze_heartbeat_coverage(
        [],
        expected_sources=["host-offline"],
        event_type="telemetry.heartbeat",
        window_start=WINDOW_START,
        window_end="2026-01-01T00:02:30Z",
        interval_seconds=60,
    )[0]

    assert result.expected_slots == 3
    assert result.observed_slots == 0
    assert result.missing_slots == 3
    assert result.missing_intervals == (
        ("2026-01-01T00:00:00.000000Z", "2026-01-01T00:02:30.000000Z"),
    )


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"interval_seconds": 0}, "positive integer"),
        ({"interval_seconds": 1.5}, "positive integer"),
        ({"window_end": WINDOW_START}, "later than"),
        ({"expected_sources": []}, "at least one"),
    ],
)
def test_invalid_coverage_configuration_is_rejected(kwargs, message):
    options = {
        "expected_sources": ["host-1"],
        "event_type": "telemetry.heartbeat",
        "window_start": WINDOW_START,
        "window_end": WINDOW_END,
        "interval_seconds": 60,
    }
    options.update(kwargs)
    with pytest.raises(ValueError, match=message):
        analyze_heartbeat_coverage([], **options)
