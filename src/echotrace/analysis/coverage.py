"""Explicit heartbeat-schedule coverage analysis.

This module measures recorded heartbeat slots against a schedule supplied by the
operator. It does not infer that security events were lost or that a source was
healthy between heartbeats.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from typing import Any, Iterable, Mapping

from ..models import EventValidationError, parse_timestamp


@dataclass(frozen=True, slots=True)
class HeartbeatCoverage:
    """Coverage summary for one explicitly expected telemetry source."""

    source: str
    expected_slots: int
    observed_slots: int
    missing_slots: int
    observed_events: int
    missing_intervals: tuple[tuple[str, str], ...]

    @property
    def coverage_fraction(self) -> float:
        return self.observed_slots / self.expected_slots

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "expected_slots": self.expected_slots,
            "observed_slots": self.observed_slots,
            "missing_slots": self.missing_slots,
            "observed_events": self.observed_events,
            "events_beyond_first_per_slot": self.observed_events - self.observed_slots,
            "coverage_fraction": self.coverage_fraction,
            "missing_intervals": [
                {"start": start, "end": end}
                for start, end in self.missing_intervals
            ],
        }


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _duration_microseconds(value: timedelta) -> int:
    return (value.days * 86_400 + value.seconds) * 1_000_000 + value.microseconds


def analyze_heartbeat_coverage(
    events: Iterable[Mapping[str, Any]],
    *,
    expected_sources: Iterable[str],
    event_type: str,
    window_start: str | datetime,
    window_end: str | datetime,
    interval_seconds: int,
) -> list[HeartbeatCoverage]:
    """Measure which fixed heartbeat slots contain at least one recorded event.

    The window is half-open: ``[window_start, window_end)``. Slots are aligned
    to ``window_start``; a final partial slot counts as one expected slot. Event
    timestamps at a slot boundary belong to the slot beginning at that boundary.
    """
    if isinstance(interval_seconds, bool) or not isinstance(interval_seconds, int) or interval_seconds <= 0:
        raise ValueError("interval_seconds must be a positive integer")

    start = parse_timestamp(window_start)
    end = parse_timestamp(window_end)
    if end <= start:
        raise ValueError("window_end must be later than window_start")

    if not isinstance(event_type, str):
        raise ValueError("event_type must be a non-empty string")
    kind = event_type.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.:-]{0,127}", kind):
        raise ValueError("event_type contains unsupported characters")

    if isinstance(expected_sources, str):
        source_values = [expected_sources]
    else:
        source_values = list(expected_sources)
    sources: list[str] = []
    for source in source_values:
        if not isinstance(source, str) or not source.strip():
            raise ValueError("each expected source must be a non-empty string")
        normalized = source.strip()
        if len(normalized) > 512:
            raise ValueError("expected source exceeds 512 characters")
        if normalized not in sources:
            sources.append(normalized)
    if not sources:
        raise ValueError("at least one expected source is required")

    interval_microseconds = interval_seconds * 1_000_000
    duration_microseconds = _duration_microseconds(end - start)
    expected_slots = (duration_microseconds + interval_microseconds - 1) // interval_microseconds
    source_set = set(sources)
    occupied: dict[str, set[int]] = {source: set() for source in sources}
    event_counts: dict[str, int] = {source: 0 for source in sources}

    for event in events:
        if not isinstance(event, Mapping):
            raise ValueError("each analyzed event must be a mapping")
        source = event.get("source")
        if not isinstance(source, str) or source not in source_set or event.get("event_type") != kind:
            continue
        try:
            timestamp = parse_timestamp(event.get("timestamp"))
        except EventValidationError as exc:
            raise ValueError(f"invalid heartbeat timestamp for source {source!r}: {exc}") from exc
        if timestamp < start or timestamp >= end:
            continue
        slot = _duration_microseconds(timestamp - start) // interval_microseconds
        occupied[source].add(slot)
        event_counts[source] += 1

    summaries: list[HeartbeatCoverage] = []
    for source in sources:
        seen = sorted(occupied[source])
        spans: list[tuple[str, str]] = []
        next_slot = 0
        for observed_slot in seen:
            if observed_slot > next_slot:
                span_start = start + timedelta(seconds=next_slot * interval_seconds)
                span_end = min(end, start + timedelta(seconds=observed_slot * interval_seconds))
                spans.append((_format_timestamp(span_start), _format_timestamp(span_end)))
            next_slot = observed_slot + 1
        if next_slot < expected_slots:
            span_start = start + timedelta(seconds=next_slot * interval_seconds)
            span_end = end
            spans.append((_format_timestamp(span_start), _format_timestamp(span_end)))

        summaries.append(
            HeartbeatCoverage(
                source=source,
                expected_slots=expected_slots,
                observed_slots=len(seen),
                missing_slots=expected_slots - len(seen),
                observed_events=event_counts[source],
                missing_intervals=tuple(spans),
            )
        )
    return summaries
