"""Small, seeded synthetic experiments for implementation-level evaluation.

The outputs validate behavior under a stated simulator only; they are not
external benchmark results or claims about real telemetry systems.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import random
from typing import Any, Sequence

from .analysis.deficit import estimate_rate_deficit


def run_synthetic_deficit_sweep(
    *,
    dropout_rates: Sequence[float],
    runs: int = 100,
    seed: int = 42,
    baseline_events_per_window: int = 20,
    target_events: int = 20,
    workload_multiplier: float = 1.0,
) -> dict[str, Any]:
    """Evaluate rate-deficit behavior against known synthetic target deletions.

    The simulator uses three equal-duration baseline windows at constant
    volume and an equal-duration target window. An optional target-only workload
    multiplier changes the number of genuinely generated events before
    independent telemetry dropout. Common random draws nest the dropout masks.
    """
    if isinstance(runs, bool) or not isinstance(runs, int) or not 1 <= runs <= 2000:
        raise ValueError("runs must be an integer from 1 to 2000")
    for name, value in (("baseline_events_per_window", baseline_events_per_window), ("target_events", target_events)):
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 10000:
            raise ValueError(f"{name} must be an integer from 1 to 10000")
    if isinstance(workload_multiplier, bool) or not isinstance(workload_multiplier, (int, float)) or not 0 <= workload_multiplier <= 5:
        raise ValueError("workload_multiplier must be numeric and between 0 and 5")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    if isinstance(dropout_rates, (str, bytes)):
        raise ValueError("dropout_rates must be a sequence of numeric rates")
    rates = list(dropout_rates)
    if not 1 <= len(rates) <= 21:
        raise ValueError("provide between 1 and 21 dropout rates")
    normalized: list[float] = []
    for value in rates:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("each dropout rate must be numeric")
        rate = float(value)
        if not 0 <= rate <= 1:
            raise ValueError("each dropout rate must be between 0 and 1")
        if rate not in normalized:
            normalized.append(rate)
    normalized.sort()
    if len(normalized) != len(rates):
        raise ValueError("dropout rates must be unique")
    scenario_target_events = round(target_events * float(workload_multiplier))
    work = runs * len(normalized) * (3 * baseline_events_per_window + scenario_target_events)
    if work > 10_000_000:
        raise ValueError("requested experiment exceeds the 10-million event-evaluation budget")

    origin = datetime(2026, 1, 1, tzinfo=timezone.utc)
    baseline_windows = [
        (origin + timedelta(hours=2 * index), origin + timedelta(hours=2 * index + 1))
        for index in range(3)
    ]
    target_window = (origin + timedelta(hours=6), origin + timedelta(hours=7))
    source = "synthetic-host"
    event_type = "synthetic.activity"
    baseline_records: list[dict[str, Any]] = []
    for start, end in baseline_windows:
        duration = (end - start).total_seconds()
        for index in range(baseline_events_per_window):
            instant = start + timedelta(seconds=duration * index / baseline_events_per_window)
            baseline_records.append({"source": source, "event_type": event_type, "timestamp": instant})

    generator = random.Random(seed)
    observations: dict[float, list[tuple[int, float]]] = {rate: [] for rate in normalized}
    for _ in range(runs):
        target_uniforms = [generator.random() for _ in range(scenario_target_events)]
        for rate in normalized:
            retained = sum(draw >= rate for draw in target_uniforms)
            dropped = scenario_target_events - retained
            target_records = [
                {
                    "source": source,
                    "event_type": event_type,
                    "timestamp": target_window[0] + timedelta(seconds=index * 3600 / max(target_events, 1)),
                }
                for index in range(retained)
            ]
            estimate = estimate_rate_deficit(
                [*baseline_records, *target_records],
                expected_sources=[source],
                event_types=[event_type],
                baseline_windows=baseline_windows,
                analysis_window=target_window,
                bootstrap_runs=0,
                seed=seed,
            )[0]
            estimated = estimate.estimated_deficit_count
            if estimated is None:
                raise RuntimeError("synthetic positive-rate baseline unexpectedly became inestimable")
            observations[rate].append((dropped, estimated))

    workload_matches_baseline = scenario_target_events == baseline_events_per_window
    points: list[dict[str, float | int]] = []
    for rate in normalized:
        pairs = observations[rate]
        true_mean = sum(actual for actual, _ in pairs) / runs
        estimate_mean = sum(estimated for _, estimated in pairs) / runs
        bias = sum(estimated - actual for actual, estimated in pairs) / runs
        mae = sum(abs(estimated - actual) for actual, estimated in pairs) / runs
        points.append({
            "dropout_rate": rate,
            "runs": runs,
            "mean_true_dropped_events": true_mean,
            "mean_estimated_shortfall": estimate_mean,
            "mean_signed_error": bias,
            "mean_absolute_error": mae,
        })
    return {
        "experiment": "synthetic_deficit_behavior_sweep",
        "seed": seed,
        "runs_per_rate": runs,
        "baseline_windows": 3,
        "baseline_events_per_window": baseline_events_per_window,
        "target_events_per_baseline_period": target_events,
        "workload_multiplier": float(workload_multiplier),
        "generated_target_events_before_dropout": scenario_target_events,
        "target_volume_multiplier_relative_to_baseline": scenario_target_events / baseline_events_per_window,
        "simulator": "Three equal one-hour baselines at constant volume; target volume scaled by workload_multiplier, then independently thinned; shared random draws across rates.",
        "points": points,
        "evidence_class": "simulated",
        "warning": (
            "Synthetic implementation-level evaluation only. When generated target volume equals baseline volume, "
            "the simulator matches the constant-rate assumption by construction; otherwise the target contains a "
            "benign workload change that can expose baseline bias. Results are not external validation, confidence "
            "intervals, or evidence about real telemetry loss."
        ),
    }
