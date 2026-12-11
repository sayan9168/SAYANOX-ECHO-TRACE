"""Observed-event provenance graph utilities.

Edges copy the subject/object relationship from a normalized event. Paths across
multiple edges are graph-connectivity inferences, not causal or attack findings.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Any, Iterable, Mapping

from ..models import EventValidationError, parse_timestamp

_MAX_TEMPORAL_PATH_STATES = 100_000


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _payload_and_sequence(record: Mapping[str, Any], fallback_sequence: int) -> tuple[Mapping[str, Any], int]:
    if "event" in record:
        event = record["event"]
        sequence = record.get("sequence", fallback_sequence)
    else:
        event = record
        sequence = fallback_sequence
    if not isinstance(event, Mapping):
        raise ValueError("each provenance event must be a mapping")
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
        raise ValueError("each provenance sequence must be a positive integer")
    return event, sequence


@dataclass(frozen=True, slots=True)
class ObservedEdge:
    """A subject-to-object relationship copied from one observed event."""

    sequence: int
    event_id: str
    subject: str
    object: str
    event_type: str
    timestamp: str

    def to_dict(self) -> dict[str, int | str]:
        return {
            "sequence": self.sequence,
            "event_id": self.event_id,
            "subject": self.subject,
            "object": self.object,
            "event_type": self.event_type,
            "timestamp": self.timestamp,
            "evidence_class": "observed",
        }


@dataclass(frozen=True, slots=True)
class ProvenancePath:
    """A derived connectivity path with explicit references to observed edges."""

    entities: tuple[str, ...]
    edges: tuple[ObservedEdge, ...]
    temporal_ordered: bool = False
    max_allowed_gap_seconds: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "classification": "inferred_connectivity_path",
            "temporal_ordering": "non_decreasing_event_time" if self.temporal_ordered else None,
            "max_allowed_gap_seconds": self.max_allowed_gap_seconds,
            "entities": list(self.entities),
            "supporting_events": [edge.to_dict() for edge in self.edges],
            "warning": "Connectivity only; this path is not proof of causality, attack activity, or event completeness. Temporal ordering alone also does not establish causality.",
        }


@dataclass(frozen=True, slots=True)
class ProvenanceGraph:
    """A directed graph whose edges each retain their supporting event record."""

    nodes: tuple[str, ...]
    edges: tuple[ObservedEdge, ...]

    def summary(self) -> dict[str, int | str]:
        return {
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "observed_event_count": len(self.edges),
            "edge_semantics": "observed subject-to-object event relationships",
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.summary(),
            "nodes": list(self.nodes),
            "edges": [edge.to_dict() for edge in self.edges],
        }

    def find_path(self, start: str, target: str, *, max_hops: int = 8) -> ProvenancePath | None:
        """Return a deterministic shortest connectivity path, if one exists.

        Edges are traversed in ledger sequence order. The traversal does not
        assert that multi-event paths are temporally causal.
        """
        if not isinstance(start, str) or not start.strip():
            raise ValueError("start entity must be a non-empty string")
        if not isinstance(target, str) or not target.strip():
            raise ValueError("target entity must be a non-empty string")
        if isinstance(max_hops, bool) or not isinstance(max_hops, int) or not 1 <= max_hops <= 256:
            raise ValueError("max_hops must be an integer from 1 to 256")
        start = start.strip()
        target = target.strip()
        if start == target:
            return ProvenancePath(entities=(start,), edges=()) if start in self.nodes else None

        adjacency: dict[str, list[ObservedEdge]] = {}
        for edge in self.edges:
            adjacency.setdefault(edge.subject, []).append(edge)

        queue: deque[tuple[str, tuple[str, ...], tuple[ObservedEdge, ...]]] = deque()
        queue.append((start, (start,), ()))
        best_depth: dict[str, int] = {start: 0}
        while queue:
            entity, entities, path_edges = queue.popleft()
            if len(path_edges) >= max_hops:
                continue
            for edge in adjacency.get(entity, ()):
                next_entity = edge.object
                if next_entity in entities:
                    continue
                next_edges = (*path_edges, edge)
                next_entities = (*entities, next_entity)
                if next_entity == target:
                    return ProvenancePath(entities=next_entities, edges=next_edges)
                depth = len(next_edges)
                if depth < best_depth.get(next_entity, max_hops + 1):
                    best_depth[next_entity] = depth
                    queue.append((next_entity, next_entities, next_edges))
        return None

    def find_temporal_path(
        self,
        start: str,
        target: str,
        *,
        max_hops: int = 8,
        since: str | datetime | None = None,
        until: str | datetime | None = None,
        max_gap_seconds: float | None = None,
    ) -> ProvenancePath | None:
        """Find a shortest path with non-decreasing event timestamps.

        Time bounds are half-open. ``max_gap_seconds``, when supplied, caps the
        time between adjacent edges. These constraints do not infer causal
        relationships or imply that adjacent events interact.
        """
        if not isinstance(start, str) or not start.strip():
            raise ValueError("start entity must be a non-empty string")
        if not isinstance(target, str) or not target.strip():
            raise ValueError("target entity must be a non-empty string")
        if isinstance(max_hops, bool) or not isinstance(max_hops, int) or not 1 <= max_hops <= 256:
            raise ValueError("max_hops must be an integer from 1 to 256")
        if max_gap_seconds is not None:
            if isinstance(max_gap_seconds, bool) or not isinstance(max_gap_seconds, (int, float)):
                raise ValueError("max_gap_seconds must be a finite non-negative number")
            try:
                max_gap_seconds = float(max_gap_seconds)
            except (OverflowError, ValueError) as exc:
                raise ValueError("max_gap_seconds must be a finite non-negative number") from exc
            if not math.isfinite(max_gap_seconds) or max_gap_seconds < 0:
                raise ValueError("max_gap_seconds must be a finite non-negative number")
        try:
            lower = parse_timestamp(since) if since is not None else None
            upper = parse_timestamp(until) if until is not None else None
        except EventValidationError as exc:
            raise ValueError(f"invalid temporal path bound: {exc}") from exc
        if lower is not None and upper is not None and lower >= upper:
            raise ValueError("since must be earlier than until")

        start, target = start.strip(), target.strip()
        if start == target:
            return (
                ProvenancePath((start,), (), temporal_ordered=True, max_allowed_gap_seconds=max_gap_seconds)
                if start in self.nodes else None
            )
        adjacency: dict[str, list[tuple[datetime, ObservedEdge]]] = {}
        for edge in self.edges:
            timestamp = parse_timestamp(edge.timestamp)
            if lower is not None and timestamp < lower:
                continue
            if upper is not None and timestamp >= upper:
                continue
            adjacency.setdefault(edge.subject, []).append((timestamp, edge))

        # Keep timestamp and visited entities in the queue state. A node-only
        # visited set would incorrectly discard a later-arriving state that can
        # continue through a temporally valid edge. Bound expansions because
        # time-constrained simple-path search can branch exponentially.
        queue: deque[tuple[str, tuple[str, ...], tuple[ObservedEdge, ...], datetime | None]] = deque()
        queue.append((start, (start,), (), None))
        explored = 0
        while queue:
            explored += 1
            if explored > _MAX_TEMPORAL_PATH_STATES:
                raise ValueError("temporal path search exceeded the 100000-state safety limit")
            entity, entities, path_edges, last_time = queue.popleft()
            if len(path_edges) >= max_hops:
                continue
            for timestamp, edge in adjacency.get(entity, ()):
                if last_time is not None and timestamp < last_time:
                    continue
                if (
                    last_time is not None
                    and max_gap_seconds is not None
                    and (timestamp - last_time).total_seconds() > max_gap_seconds
                ):
                    continue
                next_entity = edge.object
                if next_entity in entities:
                    continue
                next_edges = (*path_edges, edge)
                next_entities = (*entities, next_entity)
                if next_entity == target:
                    return ProvenancePath(
                        next_entities, next_edges, temporal_ordered=True,
                        max_allowed_gap_seconds=max_gap_seconds,
                    )
                queue.append((next_entity, next_entities, next_edges, timestamp))
        return None


def build_provenance_graph(events: Iterable[Mapping[str, Any]]) -> ProvenanceGraph:
    """Build observed edges from event subject/object fields without enrichment."""
    edges: list[ObservedEdge] = []
    event_ids: set[str] = set()
    nodes: set[str] = set()

    for fallback_sequence, record in enumerate(events, 1):
        if not isinstance(record, Mapping):
            raise ValueError("each provenance record must be a mapping")
        event, sequence = _payload_and_sequence(record, fallback_sequence)
        event_id = event.get("event_id")
        subject = event.get("subject")
        target = event.get("object")
        event_type = event.get("event_type")
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("each provenance event requires a non-empty event_id")
        event_id = event_id.strip()
        if event_id in event_ids:
            raise ValueError(f"duplicate event_id in provenance input: {event_id!r}")
        if not isinstance(subject, str) or not subject.strip():
            raise ValueError(f"event {event_id!r} requires a non-empty subject")
        if not isinstance(target, str) or not target.strip():
            raise ValueError(f"event {event_id!r} requires a non-empty object")
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError(f"event {event_id!r} requires a non-empty event_type")
        try:
            timestamp = parse_timestamp(event.get("timestamp"))
        except EventValidationError as exc:
            raise ValueError(f"event {event_id!r} has an invalid timestamp: {exc}") from exc

        event_ids.add(event_id)
        subject = subject.strip()
        target = target.strip()
        nodes.update((subject, target))
        edges.append(
            ObservedEdge(
                sequence=sequence,
                event_id=event_id,
                subject=subject,
                object=target,
                event_type=event_type.strip().lower(),
                timestamp=_format_timestamp(timestamp),
            )
        )

    edges.sort(key=lambda edge: (edge.sequence, edge.event_id))
    return ProvenanceGraph(nodes=tuple(sorted(nodes)), edges=tuple(edges))
