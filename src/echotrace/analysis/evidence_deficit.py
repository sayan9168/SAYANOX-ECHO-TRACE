"""Experimental aggregation for per-stream baseline-relative deficits.

This module aggregates the explicit rate-comparison outputs. It does not turn
those outputs into calibrated probabilities or evidence that events were lost.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Iterable

from .deficit import RateDeficitEstimate


@dataclass(frozen=True, slots=True)
class EvidenceDeficitSummary:
    """Aggregate volume shortfall across explicitly selected event streams."""

    stream_count: int
    estimable_stream_count: int
    expected_count: float | None
    observed_count: int
    estimated_shortfall_count: float | None
    deficit_fraction: float | None
    complete: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": "sum of per-stream median-baseline expected counts and non-negative volume shortfalls",
            "stream_count": self.stream_count,
            "estimable_stream_count": self.estimable_stream_count,
            "expected_count": self.expected_count,
            "observed_count": self.observed_count,
            "estimated_shortfall_count": self.estimated_shortfall_count,
            "deficit_fraction": self.deficit_fraction,
            "complete": self.complete,
            "interpretation": (
                "Experimental aggregate of baseline-relative event-volume deviations; "
                "not calibrated, not an event-loss probability, and not proof that events were lost."
            ),
        }


def aggregate_evidence_deficit(
    estimates: Iterable[RateDeficitEstimate],
) -> EvidenceDeficitSummary:
    """Aggregate per-source/event-type estimates without hiding inestimable streams.

    Totals are emitted only if every requested stream has a positive baseline
    estimate. Otherwise the partial sum would be easy to mistake for a complete
    ledger-wide estimate, so aggregate totals are ``None``.
    """
    entries = list(estimates)
    if not entries:
        raise ValueError("at least one rate-deficit estimate is required")
    if any(not isinstance(item, RateDeficitEstimate) for item in entries):
        raise ValueError("all entries must be RateDeficitEstimate instances")
    keys = [(item.source, item.event_type) for item in entries]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate source/event_type estimates are not allowed")
    for item in entries:
        if isinstance(item.observed_count, bool) or not isinstance(item.observed_count, int) or item.observed_count < 0:
            raise ValueError("observed_count must be a non-negative integer")
        if not isinstance(item.estimable, bool):
            raise ValueError("estimable must be a boolean")
        if item.estimable:
            for name, value in (("expected_count", item.expected_count), ("estimated_deficit_count", item.estimated_deficit_count)):
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                    raise ValueError(f"estimable stream {name} must be a finite non-negative number")

    estimable = [item for item in entries if item.estimable]
    complete = len(estimable) == len(entries)
    observed = sum(item.observed_count for item in entries)
    if not complete:
        return EvidenceDeficitSummary(
            stream_count=len(entries), estimable_stream_count=len(estimable),
            expected_count=None, observed_count=observed,
            estimated_shortfall_count=None, deficit_fraction=None, complete=False,
        )

    expected_values = [item.expected_count for item in entries]
    shortfall_values = [item.estimated_deficit_count for item in entries]
    if any(value is None for value in (*expected_values, *shortfall_values)):
        raise ValueError("estimable streams must include expected and shortfall counts")
    expected = sum(float(value) for value in expected_values)
    shortfall = sum(float(value) for value in shortfall_values)
    return EvidenceDeficitSummary(
        stream_count=len(entries), estimable_stream_count=len(estimable),
        expected_count=expected, observed_count=observed,
        estimated_shortfall_count=shortfall,
        deficit_fraction=(shortfall / expected if expected > 0 else None), complete=True,
    )
