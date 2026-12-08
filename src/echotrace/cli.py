"""Command-line interface for the Phase 1 evidence ledger."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from typing import Sequence
from .ingestion import ingest_mapping
from .ledger import EvidenceLedger
from .models import EventValidationError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="echotrace", description="ECHO-TRACE evidence ledger")
    sub = parser.add_subparsers(dest="command", required=True)
    ingest = sub.add_parser("ingest", help="ingest JSON Lines events")
    ingest.add_argument("--db", required=True)
    ingest.add_argument("--input", required=True)
    verify = sub.add_parser("verify", help="verify ledger integrity")
    verify.add_argument("--db", required=True)
    stats = sub.add_parser("stats", help="show ledger record count")
    stats.add_argument("--db", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    ledger = EvidenceLedger(args.db)
    if args.command == "ingest":
        path = Path(args.input)
        if not path.is_file():
            print(f"input file not found: {path}", file=sys.stderr)
            return 2
        inserted = duplicates = rejected = 0
        with path.open("r", encoding="utf-8") as stream:
            for number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    raw = json.loads(line)
                    if not isinstance(raw, dict):
                        raise EventValidationError("each JSONL line must be an object")
                    if ingest_mapping(ledger, raw):
                        inserted += 1
                    else:
                        duplicates += 1
                except (json.JSONDecodeError, EventValidationError, ValueError, RuntimeError) as exc:
                    rejected += 1
                    print(f"line {number}: {exc}", file=sys.stderr)
        print(json.dumps({"inserted": inserted, "duplicates": duplicates, "rejected": rejected, "ledger_records": ledger.count()}, sort_keys=True))
        return 1 if rejected else 0
    if args.command == "verify":
        result = ledger.verify()
        print(json.dumps({"valid": result.valid, "records_checked": result.records_checked, "error": result.error}, sort_keys=True))
        return 0 if result.valid else 1
    print(json.dumps({"records": ledger.count()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
