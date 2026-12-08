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
