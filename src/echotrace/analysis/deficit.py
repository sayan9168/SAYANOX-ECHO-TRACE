"""Transparent baseline-rate comparison for event-volume deficit research.

The estimate compares observed event counts with operator-selected baseline
windows. It is a workload-sensitive volume deviation, not proof that events
were lost and not a calibrated statistical estimator.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
import random
import re
from statistics import median
from typing import Any, Iterable, Mapping, Sequence

from ..models import EventValidationError, parse_timestamp

TimeWindow = tuple[str | datetime, str | datetime]


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _duration_seconds(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds()


def _parse_window(value: TimeWindow, name: str) -> tuple[datetime, datetime]:
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError(f"{name} must contain a start and end timestamp")
    try:
        start = parse_timestamp(value[0])
        end = parse_timestamp(value[1])
    except EventValidationError as exc:
        raise ValueError(f"invalid {name}: {exc}") from exc
    if end <= start:
        raise ValueError(f"{name} end must be later than its start")
    return start, end


def _normalized_unique(values: Iterable[str], name: str, *, lowercase: bool = False) -> list[str]:
    if isinstance(values, str):
        candidates = [values]
    else:
        candidates = list(values)
    normalized_values: list[str] = []
    for value in candidates:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"each {name} must be a non-empty string")
        normalized = value.strip().lower() if lowercase else value.strip()
        if lowercase and not re.fullmatch(r"[a-z0-9][a-z0-9_.:-]{0,127}", normalized):
            raise ValueError(f"{name} contains unsupported characters")
        if len(normalized) > 512:
            raise ValueError(f"{name} exceeds 512 characters")
        if normalized not in normalized_values:
            normalized_values.append(normalized)
    if not normalized_values:
        raise ValueError(f"at least one {name} is required")
    return normalized_values


def _percentile(values: Sequence[float], fraction: float) -> float:
    ordered = sorted(values)
    position = fraction * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def _bootstrap_median_interval(
    rates: tuple[float, ...],
    *,
    runs: int,
    generator: random.Random,
) -> tuple[float, float] | None:
    if len(rates) < 2 or runs == 0:
        return None
    medians: list[float] = []
    for _ in range(runs):
        sample = [rates[generator.randrange(len(rates))] for _ in rates]
        medians.append(float(median(sample)))
    return _percentile(medians, 0.05), _percentile(medians, 0.95)


@dataclass(frozen=True, slots=True)
class RateDeficitEstimate:
    """A per-source/category event-volume comparison against selected history."""

    source: str
    event_type: str
    baseline_rates_per_hour: tuple[float, ...]
    observed_count: int
    expected_rate_per_hour: float | None
    expected_count: float | None
    estimated_deficit_count: float | None
    deficit_fraction: float | None
    estimable: bool
    reason: str | None = None
    bootstrap_runs: int = 0
    bootstrap_seed: int = 42
    baseline_rate_bootstrap_interval: tuple[float, float] | None = None
    expected_count_bootstrap_interval: tuple[float, float] | None = None
    deficit_count_bootstrap_interval: tuple[float, float] | None = None
    uncertainty_note: str = "Bootstrap interval not available."

    def to_dict(self) -> dict[str, Any]:
        rates = list(self.baseline_rates_per_hour)
        return {
            "source": self.source,
            "event_type": self.event_type,
            "baseline_windows": len(rates),
            "baseline_rates_per_hour": rates,
            "baseline_rate_range_per_hour": {
                "minimum": min(rates),
                "maximum": max(rates),
            },
            "expected_rate_per_hour": self.expected_rate_per_hour,
            "expected_count": self.expected_count,
            "observed_count": self.observed_count,
            "estimated_deficit_count": self.estimated_deficit_count,
            "deficit_fraction": self.deficit_fraction,
            "estimable": self.estimable,
            "reason": self.reason,
            "bootstrap_runs": self.bootstrap_runs,
            "bootstrap_seed": self.bootstrap_seed,
            "baseline_rate_bootstrap_percentile_interval": (
                None
                if self.baseline_rate_bootstrap_interval is None
                else {
                    "lower": self.baseline_rate_bootstrap_interval[0],
                    "upper": self.baseline_rate_bootstrap_interval[1],
                }
            ),
            "expected_count_bootstrap_percentile_interval": (
                None
                if self.expected_count_bootstrap_interval is None
                else {
                    "lower": self.expected_count_bootstrap_interval[0],
                    "upper": self.expected_count_bootstrap_interval[1],
                }
            ),
            "deficit_count_bootstrap_percentile_interval": (
                None
                if self.deficit_count_bootstrap_interval is None
                else {
                    "lower": self.deficit_count_bootstrap_interval[0],
                    "upper": self.deficit_count_bootstrap_interval[1],
                }
            ),
            "uncertainty_note": self.uncertainty_note,
            "interpretation": "Baseline-relative event-volume deviation only; not evidence that events were lost.",
        }


def estimate_rate_deficit(
    events: Iterable[Mapping[str, Any]],
    *,
    expected_sources: Iterable[str],
    event_types: Iterable[str],
    baseline_windows: Sequence[TimeWindow],
    analysis_window: TimeWindow,
    bootstrap_runs: int = 1000,
    seed: int = 42,
) -> list[RateDeficitEstimate]:
    """Compare target counts to median per-hour rates from explicit baselines.

    All windows are half-open. Baseline windows must be mutually disjoint and
    must not overlap the analysis window. Different window durations are
    normalized to rates before taking the median. With at least two baseline
    windows, seeded bootstrap resampling reports empirical 5th/95th percentile
    intervals for the median rate and derived volume gap. These are descriptive
    sensitivity intervals, not confidence or prediction intervals.
    """
    if (
        isinstance(bootstrap_runs, bool)
        or not isinstance(bootstrap_runs, int)
        or not 0 <= bootstrap_runs <= 10_000
    ):
        raise ValueError("bootstrap_runs must be an integer from 0 to 10000")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    sources = _normalized_unique(expected_sources, "source")
    kinds = _normalized_unique(event_types, "event_type", lowercase=True)
    target_start, target_end = _parse_window(analysis_window, "analysis_window")
    if not baseline_windows:
        raise ValueError("at least one baseline window is required")
    baselines = [_parse_window(window, f"baseline_windows[{index}]") for index, window in enumerate(baseline_windows)]

    ordered_windows = sorted(baselines)
    for previous, current in zip(ordered_windows, ordered_windows[1:]):
        if current[0] < previous[1]:
            raise ValueError("baseline windows must not overlap")
    for baseline_start, baseline_end in baselines:
        if baseline_start < target_end and target_start < baseline_end:
            raise ValueError("analysis_window must not overlap a baseline window")

    target_hours = _duration_seconds(target_start, target_end) / 3600.0
    baseline_hours = [_duration_seconds(start, end) / 3600.0 for start, end in baselines]
    baseline_counts: dict[tuple[str, str], list[int]] = {
        (source, kind): [0] * len(baselines)
        for source in sources
        for kind in kinds
    }
    observed_counts: dict[tuple[str, str], int] = {
        (source, kind): 0
        for source in sources
        for kind in kinds
    }
    source_set = set(sources)
    kind_set = set(kinds)

    for event in events:
        if not isinstance(event, Mapping):
            raise ValueError("each analyzed event must be a mapping")
        source = event.get("source")
        kind = event.get("event_type")
        if not isinstance(source, str) or source not in source_set:
            continue
        if not isinstance(kind, str) or kind.strip().lower() not in kind_set:
            continue
        kind = kind.strip().lower()
        try:
            timestamp = parse_timestamp(event.get("timestamp"))
        except EventValidationError as exc:
            raise ValueError(f"invalid event timestamp for {source!r}/{kind!r}: {exc}") from exc

        key = (source, kind)
        if target_start <= timestamp < target_end:
            observed_counts[key] += 1
        for index, (baseline_start, baseline_end) in enumerate(baselines):
            if baseline_start <= timestamp < baseline_end:
                baseline_counts[key][index] += 1
                break

    estimates: list[RateDeficitEstimate] = []
    generator = random.Random(seed)
    for source in sources:
        for kind in kinds:
            key = (source, kind)
            rates = tuple(count / hours for count, hours in zip(baseline_counts[key], baseline_hours))
            expected_rate = float(median(rates))
            observed = observed_counts[key]
            rate_interval = _bootstrap_median_interval(rates, runs=bootstrap_runs, generator=generator)
            actual_bootstrap_runs = bootstrap_runs if rate_interval is not None else 0
            if not math.isfinite(expected_rate) or expected_rate <= 0:
                if rate_interval is not None:
                    uncertainty_note = (
                        "Baseline-rate resampling is descriptive; zero median means no positive volume "
                        "estimate is available."
                    )
                elif len(rates) < 2:
                    uncertainty_note = "At least two baseline windows are required for an empirical interval."
                else:
                    uncertainty_note = "Bootstrap intervals disabled by bootstrap_runs=0."
                estimates.append(
                    RateDeficitEstimate(
                        source=source,
                        event_type=kind,
                        baseline_rates_per_hour=rates,
                        observed_count=observed,
                        expected_rate_per_hour=None,
                        expected_count=None,
                        estimated_deficit_count=None,
                        deficit_fraction=None,
                        estimable=False,
                        reason="median baseline rate is zero; no positive volume expectation is available",
                        bootstrap_runs=actual_bootstrap_runs,
                        bootstrap_seed=seed,
                        baseline_rate_bootstrap_interval=rate_interval,
                        uncertainty_note=uncertainty_note,
                    )
                )
                continue

            expected_count = expected_rate * target_hours
            deficit = max(0.0, expected_count - observed)
            expected_interval = None
            deficit_interval = None
            if rate_interval is not None:
                expected_interval = (rate_interval[0] * target_hours, rate_interval[1] * target_hours)
                deficit_interval = (
                    max(0.0, expected_interval[0] - observed),
                    max(0.0, expected_interval[1] - observed),
                )
            if rate_interval is not None:
                uncertainty_note = (
                    "Empirical bootstrap percentiles from selected baseline windows; not a confidence "
                    "or prediction interval."
                )
            elif len(rates) < 2:
                uncertainty_note = "At least two baseline windows are required to summarize baseline variability."
            else:
                uncertainty_note = "Bootstrap intervals disabled by bootstrap_runs=0."
            estimates.append(
                RateDeficitEstimate(
                    source=source,
                    event_type=kind,
                    baseline_rates_per_hour=rates,
                    observed_count=observed,
                    expected_rate_per_hour=expected_rate,
                    expected_count=expected_count,
                    estimated_deficit_count=deficit,
                    deficit_fraction=deficit / expected_count,
                    estimable=True,
                    bootstrap_runs=actual_bootstrap_runs,
                    bootstrap_seed=seed,
                    baseline_rate_bootstrap_interval=rate_interval,
                    expected_count_bootstrap_interval=expected_interval,
                    deficit_count_bootstrap_interval=deficit_interval,
                    uncertainty_note=uncertainty_note,
                )
            )
    return estimates
