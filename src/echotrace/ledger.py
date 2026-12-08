"""Append-only SQLite evidence ledger with SHA-256 hash chaining."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Iterable
from .models import SecurityEvent


class LedgerError(RuntimeError):
    """Base ledger exception."""


class DuplicateEventConflict(LedgerError):
    """An event identifier was reused for different content."""


@dataclass(frozen=True, slots=True)
class VerificationResult:
    valid: bool
    records_checked: int
    error: str | None = None


class EvidenceLedger:
    """SQLite append-only ledger; local hash chains are not external trust anchors."""
    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        if self.database != ":memory:":
            Path(self.database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=30.0)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=30000")
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS ledger (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                event_json TEXT NOT NULL,
                event_hash TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                chain_hash TEXT NOT NULL,
                ingested_at TEXT NOT NULL
            )""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS ledger_no_update
                BEFORE UPDATE ON ledger BEGIN
                SELECT RAISE(ABORT, 'evidence ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS ledger_no_delete
                BEFORE DELETE ON ledger BEGIN
                SELECT RAISE(ABORT, 'evidence ledger is append-only'); END""")

    @staticmethod
    def _chain_digest(previous_hash: str, event_hash: str, sequence: int) -> str:
        return hashlib.sha256(f"{sequence}:{previous_hash}:{event_hash}".encode()).hexdigest()

    def append(self, event: SecurityEvent) -> bool:
        event_json = event.canonical_json()
        event_hash = hashlib.sha256(event_json.encode("utf-8")).hexdigest()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT event_hash FROM ledger WHERE event_id=?", (event.event_id,)).fetchone()
            if existing is not None:
                if existing["event_hash"] != event_hash:
                    raise DuplicateEventConflict(f"event_id {event.event_id!r} already exists with different content")
                return False
            head = db.execute("SELECT sequence, chain_hash FROM ledger ORDER BY sequence DESC LIMIT 1").fetchone()
            sequence = 1 if head is None else int(head["sequence"]) + 1
            previous = "0" * 64 if head is None else str(head["chain_hash"])
            chain = self._chain_digest(previous, event_hash, sequence)
            ingested = datetime.now(timezone.utc).isoformat(timespec="microseconds")
            db.execute("""INSERT INTO ledger
                (sequence,event_id,event_json,event_hash,previous_hash,chain_hash,ingested_at)
                VALUES (?,?,?,?,?,?,?)""",
                (sequence,event.event_id,event_json,event_hash,previous,chain,ingested))
            return True

    def append_many(self, events: Iterable[SecurityEvent]) -> tuple[int, int]:
        inserted = duplicates = 0
        for event in events:
            if self.append(event):
                inserted += 1
            else:
                duplicates += 1
        return inserted, duplicates

    def count(self) -> int:
        with self._connect() as db:
            return int(db.execute("SELECT COUNT(*) FROM ledger").fetchone()[0])

    def iter_events(self):
        with self._connect() as db:
            rows = db.execute("SELECT sequence,event_json,event_hash,previous_hash,chain_hash,ingested_at FROM ledger ORDER BY sequence").fetchall()
        for row in rows:
            yield {
                "sequence": int(row["sequence"]),
                "event": json.loads(row["event_json"]),
                "event_hash": row["event_hash"],
                "previous_hash": row["previous_hash"],
                "chain_hash": row["chain_hash"],
                "ingested_at": row["ingested_at"],
            }

    def verify(self) -> VerificationResult:
        checked = 0
        previous = "0" * 64
        expected_sequence = 1
        try:
            with self._connect() as db:
                rows = db.execute("SELECT sequence,event_json,event_hash,previous_hash,chain_hash FROM ledger ORDER BY sequence").fetchall()
            for row in rows:
                sequence = int(row["sequence"])
                if sequence != expected_sequence:
                    return VerificationResult(False, checked, f"sequence gap: expected {expected_sequence}, got {sequence}")
                if row["previous_hash"] != previous:
                    return VerificationResult(False, checked, f"previous hash mismatch at sequence {sequence}")
                digest = hashlib.sha256(row["event_json"].encode("utf-8")).hexdigest()
                if digest != row["event_hash"]:
                    return VerificationResult(False, checked, f"event digest mismatch at sequence {sequence}")
                chain = self._chain_digest(previous, digest, sequence)
                if chain != row["chain_hash"]:
                    return VerificationResult(False, checked, f"chain digest mismatch at sequence {sequence}")
                previous = chain
                expected_sequence += 1
                checked += 1
        except (sqlite3.Error, ValueError, TypeError, json.JSONDecodeError) as exc:
            return VerificationResult(False, checked, f"verification error: {exc}")
        return VerificationResult(True, checked)
