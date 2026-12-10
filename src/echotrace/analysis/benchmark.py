"""Reproducible sweeps over synthetic event-drop rates.

Reported percentiles describe simulated outcomes across the configured runs;
they are not confidence intervals for real telemetry loss.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import random
from statistics import fmean
from typing import Any, Iterable, Mapping

from .counterfactual import _coerce_edge, _reachable_pairs


@dataclass(frozen=True, slots=True)
class DropoutBenchmarkPoint:
    dropout_rate: float
    baseline_reachable_pairs: int
    mean_reachable_pairs: float
    minimum_reachable_pairs: int
    percentile_05_reachable_pairs: float
    percentile_95_reachable_pairs: float
    maximum_reachable_pairs: int
    mean_lost_reachable_pairs: float
    mean_retained_events: float

    def to_dict(self) -> dict[str, float | int]:
        return {
            "dropout_rate": self.dropout_rate,
            "baseline_reachable_ordered_pairs": self.baseline_reachable_pairs,
            "mean_simulated_reachable_ordered_pairs": self.mean_reachable_pairs,
            "minimum_simulated_reachable_ordered_pairs": self.minimum_reachable_pairs,
            "empirical_05th_percentile_reachable_ordered_pairs": self.percentile_05_reachable_pairs,
            "empirical_95th_percentile_reachable_ordered_pairs": self.percentile_95_reachable_pairs,
            "maximum_simulated_reachable_ordered_pairs": self.maximum_reachable_pairs,
            "mean_lost_reachable_ordered_pairs": self.mean_lost_reachable_pairs,
            "mean_retained_events": self.mean_retained_events,
        }


@dataclass(frozen=True, slots=True)
class DropoutBenchmark:
    runs: int
    seed: int
    event_count: int
    node_count: int
    baseline_reachable_pairs: int
    points: tuple[DropoutBenchmarkPoint, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "experiment_class": "simulated_missingness_sweep",
            "missingness_model": "independent Bernoulli event dropout with common random draws across rates",
            "runs_per_rate": self.runs,
            "seed": self.seed,
            "event_count": self.event_count,
            "node_count": self.node_count,
            "baseline_reachable_ordered_pairs": self.baseline_reachable_pairs,
            "results": [point.to_dict() for point in self.points],
            "interpretation": "Empirical simulated graph-connectivity sensitivity only; percentiles are not confidence intervals and results do not estimate real-world event loss or attack likelihood.",
        }


def _percentile(values: list[int], fraction: float) -> float:
    ordered = sorted(values)
    position = fraction * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def benchmark_missingness_sweep(
    events: Iterable[Mapping[str, Any]],
    *,
    dropout_rates: Iterable[float],
    runs: int = 100,
    seed: int = 42,
) -> DropoutBenchmark:
    """Sweep independent dropout levels using paired random draws per run.

    Dropout rates are sorted, unique values from 0 through 1. For each run, the
    same uniform random draw per event is reused across rates, making the masks
    nested and reducing noise when comparing rate levels. At most 21 rates and
    10000 runs are accepted to bound accidental workloads.
    """
    if isinstance(runs, bool) or not isinstance(runs, int) or not 1 <= runs <= 10_000:
        raise ValueError("runs must be an integer from 1 to 10000")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    if isinstance(dropout_rates, (int, float)):
        raise ValueError("dropout_rates must be an iterable of rate values")

    normalized_rates: list[float] = []
    try:
        raw_rates = list(dropout_rates)
    except TypeError as exc:
        raise ValueError("dropout_rates must be an iterable of rate values") from exc
    for value in raw_rates:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("each dropout rate must be a finite number between 0 and 1")
        rate = float(value)
        if not 0.0 <= rate <= 1.0:
            raise ValueError("each dropout rate must be between 0 and 1")
        if rate in normalized_rates:
            raise ValueError("dropout rates must be unique")
        normalized_rates.append(rate)
    if not normalized_rates:
        raise ValueError("at least one dropout rate is required")
    if len(normalized_rates) > 21:
        raise ValueError("at most 21 dropout rates are supported per sweep")
    normalized_rates.sort()

    edges = [_coerce_edge(record) for record in events]
    nodes = {entity for edge in edges for entity in edge}
    baseline = _reachable_pairs(nodes, edges)
    reachable_samples: dict[float, list[int]] = {rate: [] for rate in normalized_rates}
    retained_samples: dict[float, list[int]] = {rate: [] for rate in normalized_rates}
    generator = random.Random(seed)

    for _ in range(runs):
        draws = [generator.random() for _ in edges]
        for rate in normalized_rates:
            retained = [edge for edge, draw in zip(edges, draws) if draw >= rate]
            reachable_samples[rate].append(_reachable_pairs(nodes, retained))
            retained_samples[rate].append(len(retained))

    points: list[DropoutBenchmarkPoint] = []
    for rate in normalized_rates:
        outcomes = reachable_samples[rate]
        mean_reachable = fmean(outcomes)
        points.append(
            DropoutBenchmarkPoint(
                dropout_rate=rate,
                baseline_reachable_pairs=baseline,
                mean_reachable_pairs=mean_reachable,
                minimum_reachable_pairs=min(outcomes),
                percentile_05_reachable_pairs=_percentile(outcomes, 0.05),
                percentile_95_reachable_pairs=_percentile(outcomes, 0.95),
                maximum_reachable_pairs=max(outcomes),
                mean_lost_reachable_pairs=baseline - mean_reachable,
                mean_retained_events=fmean(retained_samples[rate]),
            )
        )

    return DropoutBenchmark(
        runs=runs,
        seed=seed,
        event_count=len(edges),
        node_count=len(nodes),
        baseline_reachable_pairs=baseline,
        points=tuple(points),
    )
