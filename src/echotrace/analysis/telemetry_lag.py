"""Descriptive event-timestamp to ledger-ingestion lag summaries.

The difference is a recorded timestamp relationship, not a measured sensor or
network delivery latency; source clock error can dominate it.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Iterable, Mapping

from ..models import EventValidationError, parse_timestamp


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    position = fraction * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


@dataclass(frozen=True, slots=True)
class SourceLagSummary:
    source: str
    event_count: int
    negative_lag_count: int
    minimum_seconds: float
    median_seconds: float
    p95_seconds: float
    maximum_seconds: float

    def to_dict(self) -> dict[str, int | float | str]:
        return {
            "source": self.source,
            "event_count": self.event_count,
            "negative_lag_count": self.negative_lag_count,
            "negative_lag_fraction": self.negative_lag_count / self.event_count,
            "minimum_seconds": self.minimum_seconds,
            "median_seconds": self.median_seconds,
            "p95_seconds": self.p95_seconds,
            "maximum_seconds": self.maximum_seconds,
        }


@dataclass(frozen=True, slots=True)
class TelemetryLagReport:
    total_event_count: int
    negative_lag_count: int
    sources: tuple[SourceLagSummary, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric": "ledger_ingested_at_minus_event_timestamp_seconds",
            "total_event_count": self.total_event_count,
            "negative_lag_count": self.negative_lag_count,
            "negative_lag_fraction": self.negative_lag_count / self.total_event_count if self.total_event_count else None,
            "sources": [source.to_dict() for source in self.sources],
            "interpretation": (
                "Descriptive timestamp difference only. It is not true sensor/network latency; "
                "negative values may reflect source clock skew or future-dated event timestamps."
            ),
        }


def summarize_telemetry_lag(records: Iterable[Mapping[str, Any]]) -> TelemetryLagReport:
    """Summarize event timestamp versus ledger ingestion time by source.

    Expected inputs are ledger envelopes produced by ``EvidenceLedger.iter_events``.
    No outlier threshold is assumed or applied.
    """
    grouped: dict[str, list[float]] = {}
    count = 0
    for index, record in enumerate(records, 1):
        if not isinstance(record, Mapping):
            raise ValueError(f"record {index} must be a mapping")
        event = record.get("event")
        if not isinstance(event, Mapping):
            raise ValueError(f"record {index} must contain an event mapping")
        source = event.get("source")
        if not isinstance(source, str) or not source.strip():
            raise ValueError(f"record {index} has an invalid source")
        try:
            event_time = parse_timestamp(event.get("timestamp"))
            ingested_time = parse_timestamp(record.get("ingested_at"))
        except EventValidationError as exc:
            raise ValueError(f"record {index} has an invalid timestamp: {exc}") from exc
        lag = (ingested_time - event_time).total_seconds()
        if not math.isfinite(lag):
            raise ValueError(f"record {index} has a non-finite timestamp difference")
        grouped.setdefault(source.strip(), []).append(lag)
        count += 1

    summaries: list[SourceLagSummary] = []
    for source in sorted(grouped):
        values = grouped[source]
        summaries.append(SourceLagSummary(
            source=source,
            event_count=len(values),
            negative_lag_count=sum(value < 0 for value in values),
            minimum_seconds=min(values),
            median_seconds=_percentile(values, 0.5),
            p95_seconds=_percentile(values, 0.95),
            maximum_seconds=max(values),
        ))
    negative = sum(summary.negative_lag_count for summary in summaries)
    return TelemetryLagReport(total_event_count=count, negative_lag_count=negative, sources=tuple(summaries))
