import json

from echotrace import cli
from echotrace.cli import main


def test_synthetic_experiment_cli_and_bad_args(capsys):
    assert main(["synthetic-experiment", "--drop-rate", "0", "--drop-rate", "1", "--runs", "3", "--seed", "5"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["experiment"] == "synthetic_deficit_behavior_sweep"
    assert [point["mean_true_dropped_events"] for point in report["points"]] == [0.0, 20.0]
    assert main([
        "synthetic-experiment", "--drop-rate", "0", "--runs", "1",
        "--baseline-events", "10", "--target-events", "10", "--workload-multiplier", "0.5",
    ]) == 0
    shifted = json.loads(capsys.readouterr().out)
    assert shifted["points"][0]["mean_true_dropped_events"] == 0.0
    assert shifted["points"][0]["mean_estimated_shortfall"] == 5.0
    assert main(["synthetic-experiment", "--drop-rate", "2"]) == 2
    assert "between 0 and 1" in capsys.readouterr().err


def test_lag_cli_reports_verified_ledger_records_and_enforces_limit(tmp_path, capsys):
    input_path = tmp_path / "events.jsonl"
    database = tmp_path / "events.db"
    rows = [
        {"event_id": "evt-1", "timestamp": "2026-01-01T00:00:00Z", "source": "host-1", "subject": "p1", "object": "f1", "event_type": "file.write"},
        {"event_id": "evt-2", "timestamp": "2026-01-01T00:00:01Z", "source": "host-2", "subject": "p2", "object": "f2", "event_type": "file.write"},
    ]
    input_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    assert main(["ingest", "--db", str(database), "--input", str(input_path)]) == 0
    capsys.readouterr()
    assert main(["lag", "--db", str(database), "--limit", "2"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["total_event_count"] == 2
    assert [item["source"] for item in report["sources"]] == ["host-1", "host-2"]
    assert main(["lag", "--db", str(database), "--limit", "1"]) == 2
    assert "record limit exceeded" in capsys.readouterr().err


def test_advice_command_verifies_ledger_and_marks_output_as_advisory(tmp_path, capsys, monkeypatch):
    input_path = tmp_path / "events.jsonl"
    database = tmp_path / "events.db"
    event = {
        "event_id": "evt-1", "timestamp": "2026-01-01T00:00:00Z", "source": "host-1",
        "subject": "proc:1", "object": "file:/tmp/a", "event_type": "file.write",
    }
    input_path.write_text(json.dumps(event) + "\n", encoding="utf-8")
    assert main(["ingest", "--db", str(database), "--input", str(input_path)]) == 0
    capsys.readouterr()

    monkeypatch.setattr(cli, "request_local_advice", lambda records, **kwargs: "Review event evt-1 manually.")
    assert main(["advise", "--db", str(database), "--question", "What should I inspect?", "--model", "local-model"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["records_sent"] == 1
    assert report["delivery_scope"].startswith("loopback-only")
    assert report["advisory"] == "Review event evt-1 manually."
    assert "Never execute" in report["warning"]


def test_advice_command_does_not_call_model_for_invalid_limit(tmp_path, capsys, monkeypatch):
    called = False

    def fail(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("must not be called")

    monkeypatch.setattr(cli, "request_local_advice", fail)
    assert main(["advise", "--db", str(tmp_path / "empty.db"), "--question", "x", "--model", "local-model", "--limit", "101"]) == 2
    assert not called
    assert "--limit" in capsys.readouterr().err
