import pytest

from echotrace.analysis import summarize_telemetry_lag


def record(source, event_timestamp, ingested_at):
    return {
        "sequence": 1,
        "event": {
            "event_id": "e1",
            "source": source,
            "timestamp": event_timestamp,
        },
        "ingested_at": ingested_at,
    }


def test_lag_report_computes_per_source_quantiles_and_negative_deltas():
    report = summarize_telemetry_lag([
        record("host-a", "2026-01-01T00:00:01Z", "2026-01-01T00:00:00Z"),
        record("host-a", "2026-01-01T00:00:00Z", "2026-01-01T00:00:01Z"),
        record("host-a", "2026-01-01T00:00:00Z", "2026-01-01T00:00:03Z"),
        record("host-b", "2026-01-01T00:00:00Z", "2026-01-01T00:00:05Z"),
    ])
    result = report.to_dict()
    assert result["metric"] == "ledger_ingested_at_minus_event_timestamp_seconds"
    assert result["total_event_count"] == 4
    assert result["negative_lag_count"] == 1
    host_a, host_b = result["sources"]
    assert host_a["source"] == "host-a"
    assert host_a["negative_lag_count"] == 1
    assert host_a["minimum_seconds"] == -1
    assert host_a["median_seconds"] == 1
    assert host_a["p95_seconds"] == pytest.approx(2.8)
    assert host_b["median_seconds"] == 5
    assert "not true sensor/network latency" in result["interpretation"]


def test_lag_report_handles_empty_input_and_rejects_malformed_records():
    empty = summarize_telemetry_lag([]).to_dict()
    assert empty["total_event_count"] == 0
    assert empty["negative_lag_fraction"] is None
    with pytest.raises(ValueError, match="event mapping"):
        summarize_telemetry_lag([{"ingested_at": "2026-01-01T00:00:00Z"}])
    with pytest.raises(ValueError, match="invalid timestamp"):
        summarize_telemetry_lag([record("host", "invalid", "2026-01-01T00:00:00Z")])
