import sqlite3
import pytest
from echotrace.ledger import DuplicateEventConflict, EvidenceLedger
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
