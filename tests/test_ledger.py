import sqlite3
import pytest
from echotrace.ledger import DuplicateEventConflict, EvidenceLedger, LedgerCheckpoint, LedgerError
from echotrace.normalization import normalize_event


def make_event(event_id="event-1", target="file:/tmp/a"):
    return normalize_event({"event_id":event_id,"timestamp":"2026-01-01T00:00:00Z","source":"host-1","subject":"proc:1","object":target,"event_type":"file.write","attributes":{"bytes":7}})


def test_append_and_verify(tmp_path):
    ledger=EvidenceLedger(tmp_path/"events.db")
    assert ledger.append(make_event()) is True
    result=ledger.verify()
    assert result.valid and result.records_checked == 1


def test_identical_event_is_idempotent(tmp_path):
    ledger=EvidenceLedger(tmp_path/"events.db")
    event=make_event()
    assert ledger.append(event) is True
    assert ledger.append(event) is False
    assert ledger.count() == 1


def test_conflicting_event_id_rejected(tmp_path):
    ledger=EvidenceLedger(tmp_path/"events.db")
    ledger.append(make_event())
    with pytest.raises(DuplicateEventConflict):
        ledger.append(make_event(target="file:/etc/passwd"))


def test_update_and_delete_blocked(tmp_path):
    path=tmp_path/"events.db"
    ledger=EvidenceLedger(path)
    ledger.append(make_event())
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE ledger SET event_json='{}' WHERE sequence=1")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM ledger WHERE sequence=1")


def test_modified_record_fails_verification(tmp_path):
    path=tmp_path/"events.db"
    ledger=EvidenceLedger(path)
    ledger.append(make_event())
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER ledger_no_update")
        db.execute("UPDATE ledger SET event_json='{}' WHERE sequence=1")
    result=ledger.verify()
    assert not result.valid
    assert "digest mismatch" in result.error


def test_empty_ledger_verifies(tmp_path):
    result=EvidenceLedger(tmp_path/"empty.db").verify()
    assert result.valid and result.records_checked == 0


def test_verification_checks_database_event_id_matches_payload(tmp_path):
    path = tmp_path / "events.db"
    ledger = EvidenceLedger(path)
    ledger.append(make_event())
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER ledger_no_update")
        db.execute("UPDATE ledger SET event_id='other-id' WHERE sequence=1")

    result = ledger.verify()
    assert not result.valid
    assert "event identifier mismatch" in result.error


def test_checkpoint_anchors_prefix_and_allows_later_appends(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.db")
    ledger.append(make_event("event-1"))
    checkpoint = ledger.create_checkpoint()
    assert checkpoint.sequence == 1
    assert ledger.verify(checkpoint).valid

    ledger.append(make_event("event-2", target="file:/tmp/b"))
    result = ledger.verify(checkpoint)
    assert result.valid and result.records_checked == 2


def test_checkpoint_detects_rewritten_prefix_and_ahead_anchor(tmp_path):
    path = tmp_path / "events.db"
    ledger = EvidenceLedger(path)
    ledger.append(make_event("event-1"))
    checkpoint = ledger.create_checkpoint()

    mismatch = LedgerCheckpoint(sequence=1, head_hash="f" * 64)
    result = ledger.verify(mismatch)
    assert not result.valid
    assert "checkpoint mismatch" in result.error

    ahead = LedgerCheckpoint(sequence=2, head_hash="a" * 64)
    result = ledger.verify(ahead)
    assert not result.valid
    assert "ahead of ledger" in result.error

    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER ledger_no_update")
        db.execute("UPDATE ledger SET event_json='{}' WHERE sequence=1")
    result = ledger.verify(checkpoint)
    assert not result.valid
    assert "digest mismatch" in result.error
    with pytest.raises(LedgerError, match="cannot checkpoint invalid ledger"):
        ledger.create_checkpoint()


def test_checkpoint_mapping_validation():
    with pytest.raises(ValueError, match="lowercase SHA-256"):
        LedgerCheckpoint(sequence=1, head_hash="not-a-digest")
    with pytest.raises(ValueError, match="exactly"):
        LedgerCheckpoint.from_mapping({"schema_version": 1, "sequence": 0, "head_hash": "0" * 64, "extra": True})
    with pytest.raises(ValueError, match="zero hash"):
        LedgerCheckpoint.from_mapping({"schema_version": 1, "sequence": 0, "head_hash": "1" * 64})


def test_in_memory_ledger_persists_across_connections():
    ledger = EvidenceLedger(":memory:")
    assert ledger.append(make_event()) is True
    assert ledger.count() == 1
    assert ledger.verify().valid


def test_iter_events_filters_and_paginates_after_filtering(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.db")
    ledger.append(make_event("event-1", target="file:/tmp/a"))
    ledger.append(make_event("event-2", target="file:/tmp/b"))
    ledger.append(normalize_event({
        "event_id": "event-3",
        "timestamp": "2026-01-01T00:01:00Z",
        "source": "host-2",
        "subject": "proc:2",
        "object": "file:/tmp/c",
        "event_type": "file.read",
    }))

    records = list(ledger.iter_events(source="host-1", event_type="file.write", limit=1, offset=1))
    assert len(records) == 1
    assert records[0]["sequence"] == 2
    assert records[0]["event"]["event_id"] == "event-2"
    assert list(ledger.iter_events(after="2026-01-01T00:01:00Z"))[0]["event"]["event_id"] == "event-3"


def test_iter_events_rejects_invalid_time_range(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.db")
    with pytest.raises(ValueError, match="earlier"):
        list(ledger.iter_events(after="2026-01-02T00:00:00Z", before="2026-01-01T00:00:00Z"))
