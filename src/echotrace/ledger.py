"""Append-only SQLite evidence ledger with SHA-256 hash chaining."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from typing import Iterable, Iterator, Mapping
import uuid

from .models import SecurityEvent, parse_timestamp


ZERO_HASH = "0" * 64
_CHECKPOINT_FIELDS = {"schema_version", "sequence", "head_hash"}


class LedgerError(RuntimeError):
    """Base ledger exception."""


class DuplicateEventConflict(LedgerError):
    """An event identifier was reused for different content."""


@dataclass(frozen=True, slots=True)
class VerificationResult:
    valid: bool
    records_checked: int
    error: str | None = None


@dataclass(frozen=True, slots=True)
class LedgerCheckpoint:
    """A portable anchor for one verified prefix of a ledger."""

    sequence: int
    head_hash: str
    schema_version: int = 1

    def __post_init__(self) -> None:
        if isinstance(self.schema_version, bool) or not isinstance(self.schema_version, int) or self.schema_version != 1:
            raise ValueError("unsupported checkpoint schema_version")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 0:
            raise ValueError("checkpoint sequence must be a non-negative integer")
        if not isinstance(self.head_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", self.head_hash):
            raise ValueError("checkpoint head_hash must be a lowercase SHA-256 digest")
        if self.sequence == 0 and self.head_hash != ZERO_HASH:
            raise ValueError("empty-ledger checkpoint must use the zero hash")

    def to_dict(self) -> dict[str, int | str]:
        return {
            "schema_version": self.schema_version,
            "sequence": self.sequence,
            "head_hash": self.head_hash,
        }

    @classmethod
    def from_mapping(cls, value: Mapping[str, object]) -> "LedgerCheckpoint":
        if not isinstance(value, Mapping):
            raise ValueError("checkpoint must be a JSON object")
        if set(value) != _CHECKPOINT_FIELDS:
            raise ValueError("checkpoint must contain exactly schema_version, sequence, and head_hash")
        version = value["schema_version"]
        sequence = value["sequence"]
        head_hash = value["head_hash"]
        if isinstance(version, bool) or not isinstance(version, int) or version != 1:
            raise ValueError("unsupported checkpoint schema_version")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
            raise ValueError("checkpoint sequence must be a non-negative integer")
        if not isinstance(head_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", head_hash):
            raise ValueError("checkpoint head_hash must be a lowercase SHA-256 digest")
        if sequence == 0 and head_hash != ZERO_HASH:
            raise ValueError("empty-ledger checkpoint must use the zero hash")
        return cls(sequence=sequence, head_hash=head_hash, schema_version=version)


class EvidenceLedger:
    """SQLite append-only ledger; local hash chains are not external trust anchors."""

    def __init__(self, database: str | Path) -> None:
        self.database = str(database) if str(database) == ":memory:" else str(Path(database).expanduser())
        self._memory_uri: str | None = None
        self._memory_keeper: sqlite3.Connection | None = None
        if self.database == ":memory:":
            # Each sqlite3.connect(":memory:") call creates a different database.
            # Keep a shared-cache connection alive so normal ledger methods see
            # the same in-memory database across their short-lived connections.
            self._memory_uri = f"file:echotrace-{uuid.uuid4().hex}?mode=memory&cache=shared"
            self._memory_keeper = sqlite3.connect(self._memory_uri, uri=True, timeout=30.0)
        else:
            Path(self.database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        target = self._memory_uri or self.database
        db = sqlite3.connect(target, uri=self._memory_uri is not None, timeout=30.0)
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
        return hashlib.sha256(f"{sequence}:{previous_hash}:{event_hash}".encode("utf-8")).hexdigest()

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
            previous = ZERO_HASH if head is None else str(head["chain_hash"])
            chain = self._chain_digest(previous, event_hash, sequence)
            ingested = datetime.now(timezone.utc).isoformat(timespec="microseconds")
            db.execute("""INSERT INTO ledger
                (sequence,event_id,event_json,event_hash,previous_hash,chain_hash,ingested_at)
                VALUES (?,?,?,?,?,?,?)""",
                (sequence, event.event_id, event_json, event_hash, previous, chain, ingested))
            return True

    def append_many(self, events: Iterable[SecurityEvent]) -> tuple[int, int]:
        """Append events one at a time; return counts of inserted and identical duplicates."""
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

    def iter_events(
        self,
        *,
        source: str | None = None,
        subject: str | None = None,
        object_id: str | None = None,
        event_type: str | None = None,
        after: str | datetime | None = None,
        before: str | datetime | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> Iterator[dict[str, object]]:
        """Yield ledger records in append order, optionally filtering event fields.

        ``after`` is inclusive and ``before`` is exclusive. Pagination is
        applied after filtering. Results include the event and ledger hashes.
        """
        if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 1):
            raise ValueError("limit must be a positive integer")
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError("offset must be a non-negative integer")
        start = parse_timestamp(after) if after is not None else None
        end = parse_timestamp(before) if before is not None else None
        if start is not None and end is not None and start >= end:
            raise ValueError("after must be earlier than before")

        db = self._connect()
        try:
            cursor = db.execute("""SELECT sequence,event_json,event_hash,previous_hash,chain_hash,ingested_at
                FROM ledger ORDER BY sequence""")
            skipped = emitted = 0
            for row in cursor:
                event = json.loads(row["event_json"])
                if not isinstance(event, dict):
                    raise LedgerError(f"event at sequence {row['sequence']} is not a JSON object")
                if source is not None and event.get("source") != source:
                    continue
                if subject is not None and event.get("subject") != subject:
                    continue
                if object_id is not None and event.get("object") != object_id:
                    continue
                if event_type is not None and event.get("event_type") != event_type:
                    continue
                if start is not None or end is not None:
                    timestamp = parse_timestamp(event.get("timestamp"))
                    if start is not None and timestamp < start:
                        continue
                    if end is not None and timestamp >= end:
                        continue
                if skipped < offset:
                    skipped += 1
                    continue
                yield {
                    "sequence": int(row["sequence"]),
                    "event": event,
                    "event_hash": row["event_hash"],
                    "previous_hash": row["previous_hash"],
                    "chain_hash": row["chain_hash"],
                    "ingested_at": row["ingested_at"],
                }
                emitted += 1
                if limit is not None and emitted >= limit:
                    break
        finally:
            db.close()

    @staticmethod
    def _verify_rows(rows: list[sqlite3.Row]) -> VerificationResult:
        checked = 0
        previous = ZERO_HASH
        expected_sequence = 1
        try:
            for row in rows:
                sequence = int(row["sequence"])
                if sequence != expected_sequence:
                    return VerificationResult(False, checked, f"sequence gap: expected {expected_sequence}, got {sequence}")
                if row["previous_hash"] != previous:
                    return VerificationResult(False, checked, f"previous hash mismatch at sequence {sequence}")
                event_json = row["event_json"]
                if not isinstance(event_json, str):
                    return VerificationResult(False, checked, f"event payload is not text at sequence {sequence}")
                digest = hashlib.sha256(event_json.encode("utf-8")).hexdigest()
                if digest != row["event_hash"]:
                    return VerificationResult(False, checked, f"event digest mismatch at sequence {sequence}")
                event = json.loads(event_json)
                if not isinstance(event, dict):
                    return VerificationResult(False, checked, f"event payload is not an object at sequence {sequence}")
                if event.get("event_id") != row["event_id"]:
                    return VerificationResult(False, checked, f"event identifier mismatch at sequence {sequence}")
                canonical = json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
                if canonical != event_json:
                    return VerificationResult(False, checked, f"non-canonical event JSON at sequence {sequence}")
                chain = EvidenceLedger._chain_digest(previous, digest, sequence)
                if chain != row["chain_hash"]:
                    return VerificationResult(False, checked, f"chain digest mismatch at sequence {sequence}")
                previous = chain
                expected_sequence += 1
                checked += 1
        except (sqlite3.Error, ValueError, TypeError, UnicodeError) as exc:
            return VerificationResult(False, checked, f"verification error: {exc}")
        return VerificationResult(True, checked)

    def verify(
        self,
        checkpoint: LedgerCheckpoint | Mapping[str, object] | None = None,
    ) -> VerificationResult:
        """Verify the chain and, optionally, a checkpointed ledger prefix."""
        parsed_checkpoint: LedgerCheckpoint | None = None
        if checkpoint is not None:
            try:
                parsed_checkpoint = checkpoint if isinstance(checkpoint, LedgerCheckpoint) else LedgerCheckpoint.from_mapping(checkpoint)
            except (TypeError, ValueError) as exc:
                return VerificationResult(False, 0, f"invalid checkpoint: {exc}")

        try:
            with self._connect() as db:
                db.execute("BEGIN")
                rows = db.execute("""SELECT sequence,event_id,event_json,event_hash,previous_hash,chain_hash
                    FROM ledger ORDER BY sequence""").fetchall()
            result = self._verify_rows(rows)
        except (sqlite3.Error, OSError) as exc:
            return VerificationResult(False, 0, f"verification error: {exc}")

        if not result.valid or parsed_checkpoint is None:
            return result
        if parsed_checkpoint.sequence > len(rows):
            return VerificationResult(
                False,
                result.records_checked,
                f"checkpoint is ahead of ledger: expected at least {parsed_checkpoint.sequence} records, found {len(rows)}",
            )
        actual_hash = ZERO_HASH if parsed_checkpoint.sequence == 0 else str(rows[parsed_checkpoint.sequence - 1]["chain_hash"])
        if actual_hash != parsed_checkpoint.head_hash:
            return VerificationResult(False, result.records_checked, f"checkpoint mismatch at sequence {parsed_checkpoint.sequence}")
        return result

    def create_checkpoint(self) -> LedgerCheckpoint:
        """Create an anchor for the current verified ledger head."""
        try:
            with self._connect() as db:
                db.execute("BEGIN")
                rows = db.execute("""SELECT sequence,event_id,event_json,event_hash,previous_hash,chain_hash
                    FROM ledger ORDER BY sequence""").fetchall()
        except (sqlite3.Error, OSError) as exc:
            raise LedgerError(f"could not read ledger for checkpoint: {exc}") from exc
        result = self._verify_rows(rows)
        if not result.valid:
            raise LedgerError(f"cannot checkpoint invalid ledger: {result.error}")
        head_hash = ZERO_HASH if not rows else str(rows[-1]["chain_hash"])
        return LedgerCheckpoint(sequence=len(rows), head_hash=head_hash)
