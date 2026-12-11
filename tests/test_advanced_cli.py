import json
from datetime import datetime, timedelta

from echotrace.cli import main


def make_event(event_id, timestamp, subject, target, event_type):
    return {
        "event_id": event_id,
        "timestamp": timestamp,
        "source": "host-1",
        "subject": subject,
        "object": target,
        "event_type": event_type,
    }


def test_deficit_provenance_and_counterfactual_cli(tmp_path, capsys):
    input_path = tmp_path / "events.jsonl"
    database = tmp_path / "events.db"
    events = []
    index = 0

    for count, start_text, span_hours in [
        (2, "2026-01-01T00:00:00+00:00", 1),
        (8, "2026-01-01T01:00:00+00:00", 2),
        (4, "2026-01-01T03:00:00+00:00", 2),
    ]:
        start = datetime.fromisoformat(start_text)
        step = timedelta(seconds=span_hours * 3600 / count)
        for offset in range(count):
            events.append(make_event(
                f"write-{index}",
                (start + step * offset).isoformat().replace("+00:00", "Z"),
                "proc:1",
                "file:/tmp/a",
                "file.write",
            ))
            index += 1
    events.append(make_event(
        "connect-1", "2026-01-01T05:00:00Z", "file:/tmp/a", "net:example.test:443", "network.connect"
    ))
    input_path.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")

    assert main(["ingest", "--db", str(database), "--input", str(input_path)]) == 0
    capsys.readouterr()

    assert main([
        "deficit", "--db", str(database), "--source", "host-1", "--event-type", "file.write",
        "--baseline-window", "2026-01-01T00:00:00Z/2026-01-01T01:00:00Z",
        "--baseline-window", "2026-01-01T01:00:00Z/2026-01-01T03:00:00Z",
        "--start", "2026-01-01T03:00:00Z", "--end", "2026-01-01T05:00:00Z",
        "--bootstrap-runs", "200", "--seed", "7",
    ]) == 0
    deficit_report = json.loads(capsys.readouterr().out)
    deficit = deficit_report["estimates"][0]
    assert deficit["expected_rate_per_hour"] == 3.0
    assert deficit["observed_count"] == 4
    assert deficit["estimated_deficit_count"] == 2.0
    assert deficit_report["bootstrap"]["runs"] == 200
    assert deficit_report["bootstrap"]["seed"] == 7
    assert deficit_report["bootstrap"]["percentiles"] == [5, 95]
    assert "sampled with replacement" in deficit_report["bootstrap"]["resampling_unit"]
    assert deficit["bootstrap_runs"] == 200
    assert "not confidence or prediction intervals" in deficit_report["warning"]
    assert deficit_report["experimental_evidence_deficit_summary"]["complete"] is True
    assert deficit_report["experimental_evidence_deficit_summary"]["estimated_shortfall_count"] == 2.0

    assert main([
        "provenance", "--db", str(database), "--from-entity", "proc:1", "--to-entity", "net:example.test:443",
        "--temporal-order",
    ]) == 0
    provenance = json.loads(capsys.readouterr().out)
    assert provenance["graph"]["edge_count"] == len(events)
    assert provenance["path"]["classification"] == "inferred_connectivity_path"

    assert main([
        "provenance", "--db", str(database), "--from-entity", "proc:1", "--to-entity", "net:example.test:443",
        "--temporal-order", "--max-gap-seconds", "18000",
    ]) == 0
    bounded_provenance = json.loads(capsys.readouterr().out)
    assert bounded_provenance["path"] is not None
    assert bounded_provenance["path"]["max_allowed_gap_seconds"] == 18000.0
    assert main([
        "provenance", "--db", str(database), "--max-gap-seconds", "1",
    ]) == 2
    assert "require --temporal-order" in capsys.readouterr().err

    assert main([
        "counterfactual", "--db", str(database), "--drop-rate", "1", "--runs", "2", "--seed", "7",
    ]) == 0
    counterfactual = json.loads(capsys.readouterr().out)
    assert counterfactual["outcome_class"] == "simulated_missingness"
    assert counterfactual["mean_simulated_reachable_ordered_pairs"] == 0.0
    assert counterfactual["mean_lost_reachable_ordered_pairs"] == 3.0

    assert main([
        "benchmark", "--db", str(database), "--drop-rate", "0", "--drop-rate", "1",
        "--runs", "3", "--seed", "7",
    ]) == 0
    benchmark = json.loads(capsys.readouterr().out)
    assert benchmark["experiment_class"] == "simulated_missingness_sweep"
    assert benchmark["results"][0]["mean_simulated_reachable_ordered_pairs"] == 3.0
    assert benchmark["results"][1]["mean_simulated_reachable_ordered_pairs"] == 0.0
