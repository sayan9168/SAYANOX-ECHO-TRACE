"""Reproducible synthetic-missingness sensitivity analysis.

This simulates deletion of recorded edges from an analysis graph. It never
changes the ledger or creates purported replacement/observed events.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
import random
from statistics import fmean
from typing import Any, Iterable, Mapping


@dataclass(frozen=True, slots=True)
class MissingnessSensitivity:
    """Connectivity sensitivity under a seeded per-event dropout simulation."""

    dropout_rate: float
    runs: int
    seed: int
    event_count: int
    node_count: int
    baseline_reachable_pairs: int
    mean_simulated_reachable_pairs: float
    minimum_simulated_reachable_pairs: int
    maximum_simulated_reachable_pairs: int
    mean_lost_reachable_pairs: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "outcome_class": "simulated_missingness",
            "missingness_model": "independent Bernoulli event dropout",
            "dropout_rate": self.dropout_rate,
            "runs": self.runs,
            "seed": self.seed,
            "event_count": self.event_count,
            "node_count": self.node_count,
            "baseline_reachable_ordered_pairs": self.baseline_reachable_pairs,
            "mean_simulated_reachable_ordered_pairs": self.mean_simulated_reachable_pairs,
            "minimum_simulated_reachable_ordered_pairs": self.minimum_simulated_reachable_pairs,
            "maximum_simulated_reachable_ordered_pairs": self.maximum_simulated_reachable_pairs,
            "mean_lost_reachable_ordered_pairs": self.mean_lost_reachable_pairs,
            "interpretation": "Sensitivity of graph connectivity to synthetic record deletion; not an estimate of real-world event loss or attack likelihood.",
        }


def _coerce_edge(record: Mapping[str, Any]) -> tuple[str, str]:
    if not isinstance(record, Mapping):
        raise ValueError("each simulated event must be a mapping")
    event = record.get("event", record)
    if not isinstance(event, Mapping):
        raise ValueError("each simulated event must be a mapping")
    subject = event.get("subject")
    target = event.get("object")
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("each simulated event requires a non-empty subject")
    if not isinstance(target, str) or not target.strip():
        raise ValueError("each simulated event requires a non-empty object")
    return subject.strip(), target.strip()


def _reachable_pairs(nodes: set[str], edges: Iterable[tuple[str, str]]) -> int:
    adjacency: dict[str, set[str]] = {node: set() for node in nodes}
    for subject, target in edges:
        adjacency.setdefault(subject, set()).add(target)

    total = 0
    for source in nodes:
        reached: set[str] = set()
        queue = deque(adjacency.get(source, ()))
        while queue:
            current = queue.popleft()
            if current == source or current in reached:
                continue
            reached.add(current)
            queue.extend(adjacency.get(current, ()))
        total += len(reached)
    return total


def simulate_missingness_sensitivity(
    events: Iterable[Mapping[str, Any]],
    *,
    dropout_rate: float,
    runs: int = 100,
    seed: int = 42,
) -> MissingnessSensitivity:
    """Simulate event-level dropout and summarize directed graph reachability.

    The entity set remains fixed across runs, so dropping every edge produces
    zero reachable ordered pairs while retaining the original node count.
    ``runs`` is capped to keep accidental excessive workloads bounded.
    """
    if isinstance(dropout_rate, bool) or not isinstance(dropout_rate, (int, float)) or not math.isfinite(dropout_rate):
        raise ValueError("dropout_rate must be a finite number between 0 and 1")
    rate = float(dropout_rate)
    if not 0.0 <= rate <= 1.0:
        raise ValueError("dropout_rate must be between 0 and 1")
    if isinstance(runs, bool) or not isinstance(runs, int) or not 1 <= runs <= 10_000:
        raise ValueError("runs must be an integer from 1 to 10000")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    edges = [_coerce_edge(record) for record in events]
    nodes = {entity for edge in edges for entity in edge}
    baseline = _reachable_pairs(nodes, edges)
    generator = random.Random(seed)
    results: list[int] = []
    for _ in range(runs):
        retained = [edge for edge in edges if generator.random() >= rate]
        results.append(_reachable_pairs(nodes, retained))

    mean_reachable = fmean(results)
    return MissingnessSensitivity(
        dropout_rate=rate,
        runs=runs,
        seed=seed,
        event_count=len(edges),
        node_count=len(nodes),
        baseline_reachable_pairs=baseline,
        mean_simulated_reachable_pairs=mean_reachable,
        minimum_simulated_reachable_pairs=min(results),
        maximum_simulated_reachable_pairs=max(results),
        mean_lost_reachable_pairs=baseline - mean_reachable,
    )
