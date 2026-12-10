import hashlib
import json
from echotrace.cli import main


def test_cli_ingest_and_verify(tmp_path, capsys):
    source=tmp_path/"events.jsonl"
    database=tmp_path/"events.db"
    event={"timestamp":"2026-01-01T00:00:00Z","source":"host-1","subject":"proc:1","object":"file:/tmp/a","event_type":"file.write"}
    source.write_text(json.dumps(event)+"\n",encoding="utf-8")
    assert main(["ingest","--db",str(database),"--input",str(source)]) == 0
    assert json.loads(capsys.readouterr().out)["inserted"] == 1
    assert main(["verify","--db",str(database)]) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True


def test_cli_checkpoint_verify_and_query(tmp_path, capsys):
    source = tmp_path / "events.jsonl"
    database = tmp_path / "events.db"
    checkpoint = tmp_path / "trust-anchor.json"
    events = [
        {"event_id": "one", "timestamp": "2026-01-01T00:00:00Z", "source": "host-1", "subject": "proc:1", "object": "file:/tmp/a", "event_type": "file.write"},
        {"event_id": "two", "timestamp": "2026-01-01T00:01:00Z", "source": "host-1", "subject": "proc:2", "object": "file:/tmp/b", "event_type": "file.read"},
    ]
    source.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")
    assert main(["ingest", "--db", str(database), "--input", str(source)]) == 0
    capsys.readouterr()

    assert main(["checkpoint", "--db", str(database), "--output", str(checkpoint)]) == 0
    checkpoint_result = json.loads(capsys.readouterr().out)
    assert checkpoint_result["sequence"] == 2
    assert main(["verify", "--db", str(database), "--checkpoint", str(checkpoint)]) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True

    assert main(["query", "--db", str(database), "--source", "host-1", "--event-type", "FILE.READ"]) == 0
    record = json.loads(capsys.readouterr().out)
    assert record["sequence"] == 2
    assert record["event"]["event_id"] == "two"


def test_checkpoint_cannot_overwrite_its_database(tmp_path, capsys):
    database = tmp_path / "events.db"
    source = tmp_path / "events.jsonl"
    source.write_text("", encoding="utf-8")
    assert main(["ingest", "--db", str(database), "--input", str(source)]) == 0
    capsys.readouterr()

    assert main(["checkpoint", "--db", str(database), "--output", str(database), "--force"]) == 2
    assert "must not overwrite" in capsys.readouterr().err
    assert main(["verify", "--db", str(database)]) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True


def test_cli_export_is_reingestable_and_protects_existing_output(tmp_path, capsys):
    input_path = tmp_path / "input.jsonl"
    database = tmp_path / "source.db"
    export_path = tmp_path / "export.jsonl"
    restored_database = tmp_path / "restored.db"
    events = [
        {"event_id": "export-1", "timestamp": "2026-01-01T00:00:00Z", "source": "host-1", "subject": "proc:1", "object": "file:/tmp/a", "event_type": "file.write"},
        {"event_id": "export-2", "timestamp": "2026-01-01T00:01:00Z", "source": "host-1", "subject": "proc:1", "object": "file:/tmp/b", "event_type": "file.read"},
    ]
    input_path.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")
    assert main(["ingest", "--db", str(database), "--input", str(input_path)]) == 0
    capsys.readouterr()

    assert main(["export", "--db", str(database), "--output", str(export_path)]) == 0
    metadata = json.loads(capsys.readouterr().out)
    exported_bytes = export_path.read_bytes()
    assert metadata["exported_records"] == 2
    assert metadata["sha256"] == hashlib.sha256(exported_bytes).hexdigest()
    assert [json.loads(line)["event_id"] for line in exported_bytes.decode().splitlines()] == ["export-1", "export-2"]

    assert main(["export", "--db", str(database), "--output", str(export_path)]) == 2
    assert "File exists" in capsys.readouterr().err
    assert export_path.read_bytes() == exported_bytes

    assert main(["ingest", "--db", str(restored_database), "--input", str(export_path)]) == 0
    assert json.loads(capsys.readouterr().out)["inserted"] == 2
    assert main(["verify", "--db", str(restored_database)]) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True

    assert main([
        "export", "--db", str(database), "--output", str(export_path), "--force",
        "--source", "host-1", "--event-type", "FILE.READ",
    ]) == 0
    filtered_metadata = json.loads(capsys.readouterr().out)
    assert filtered_metadata["exported_records"] == 1
    assert json.loads(export_path.read_text(encoding="utf-8"))["event_id"] == "export-2"
    assert main(["export", "--db", str(database), "--output", str(database), "--force"]) == 2
    assert "must not overwrite" in capsys.readouterr().err
    assert main(["verify", "--db", str(database)]) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True


def test_cli_heartbeat_coverage_includes_expected_offline_source(tmp_path, capsys):
    source = tmp_path / "events.jsonl"
    database = tmp_path / "events.db"
    events = [
        {"timestamp": "2026-01-01T00:00:10Z", "source": "host-1", "subject": "sensor", "object": "collector", "event_type": "telemetry.heartbeat"},
        {"timestamp": "2026-01-01T00:02:10Z", "source": "host-1", "subject": "sensor", "object": "collector", "event_type": "telemetry.heartbeat"},
    ]
    source.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")
    assert main(["ingest", "--db", str(database), "--input", str(source)]) == 0
    capsys.readouterr()

    assert main([
        "coverage", "--db", str(database), "--source", "host-1", "--source", "host-1", "--source", "host-offline",
        "--event-type", "telemetry.heartbeat", "--interval-seconds", "60",
        "--start", "2026-01-01T00:00:00Z", "--end", "2026-01-01T00:03:00Z",
    ]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["sources"][0]["observed_slots"] == 2
    assert report["sources"][0]["missing_slots"] == 1
    assert report["sources"][1]["observed_slots"] == 0
    assert report["sources"][1]["missing_slots"] == 3
