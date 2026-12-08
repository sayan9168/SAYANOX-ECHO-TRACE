import pytest

from echotrace.analysis import build_provenance_graph


def observed(sequence, event_id, subject, target, timestamp, event_type="process.open"):
    return {
        "sequence": sequence,
        "event": {
            "event_id": event_id,
            "subject": subject,
            "object": target,
            "event_type": event_type,
            "timestamp": timestamp,
        },
    }


def test_graph_retains_observed_edges_and_labels_paths_as_inferred():
    graph = build_provenance_graph([
        observed(1, "e1", "proc:1", "file:/tmp/a", "2026-01-01T00:00:00Z"),
        observed(2, "e2", "file:/tmp/a", "net:example:443", "2026-01-01T00:00:01Z", "network.connect"),
    ])

    assert graph.summary()["node_count"] == 3
    assert graph.summary()["edge_count"] == 2
    assert graph.edges[0].to_dict()["evidence_class"] == "observed"
    path = graph.find_path("proc:1", "net:example:443")
    assert path is not None
    assert path.entities == ("proc:1", "file:/tmp/a", "net:example:443")
    assert [edge.event_id for edge in path.edges] == ["e1", "e2"]
    assert path.to_dict()["classification"] == "inferred_connectivity_path"
    assert "not proof of causality" in path.to_dict()["warning"]


def test_graph_path_is_directed_and_respects_hop_limit():
    graph = build_provenance_graph([
        observed(1, "e1", "a", "b", "2026-01-01T00:00:00Z"),
        observed(2, "e2", "b", "c", "2026-01-01T00:00:01Z"),
    ])
    assert graph.find_path("c", "a") is None
    assert graph.find_path("a", "c", max_hops=1) is None
    assert graph.find_path("a", "c", max_hops=2) is not None


def test_graph_rejects_duplicate_event_ids_and_invalid_hop_limits():
    duplicate = [
        observed(1, "same", "a", "b", "2026-01-01T00:00:00Z"),
        observed(2, "same", "b", "c", "2026-01-01T00:00:01Z"),
    ]
    with pytest.raises(ValueError, match="duplicate event_id"):
        build_provenance_graph(duplicate)

    graph = build_provenance_graph([])
    with pytest.raises(ValueError, match="max_hops"):
        graph.find_path("a", "b", max_hops=0)
