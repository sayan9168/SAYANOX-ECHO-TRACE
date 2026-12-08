"""Command-line interface for the ECHO-TRACE evidence ledger."""
from __future__ import annotations

import argparse
from datetime import datetime
from itertools import chain
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from typing import Sequence

from .analysis import (
    analyze_heartbeat_coverage,
    build_provenance_graph,
    estimate_rate_deficit,
    simulate_missingness_sensitivity,
)
from .ledger import EvidenceLedger, LedgerCheckpoint, LedgerError
from .models import EventValidationError, parse_timestamp
from .ingestion import ingest_mapping


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="echotrace", description="ECHO-TRACE evidence ledger")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="ingest JSON Lines events")
    ingest.add_argument("--db", required=True)
    ingest.add_argument("--input", required=True)

    verify = sub.add_parser("verify", help="verify ledger integrity and an optional checkpoint")
    verify.add_argument("--db", required=True)
    verify.add_argument("--checkpoint", help="verify a previously exported checkpoint JSON file")

    checkpoint = sub.add_parser("checkpoint", help="write a portable anchor for the current ledger head")
    checkpoint.add_argument("--db", required=True)
    checkpoint.add_argument("--output", required=True)
    checkpoint.add_argument("--force", action="store_true", help="replace an existing checkpoint file")

    stats = sub.add_parser("stats", help="show ledger record count")
    stats.add_argument("--db", required=True)

    query = sub.add_parser("query", help="filter and inspect ledger records as JSON Lines")
    query.add_argument("--db", required=True)
    query.add_argument("--source")
    query.add_argument("--subject")
    query.add_argument("--object", dest="object_id")
    query.add_argument("--event-type", help="exact event type (case-insensitive)")
    query.add_argument("--since", help="inclusive ISO-8601 lower timestamp bound")
    query.add_argument("--until", help="exclusive ISO-8601 upper timestamp bound")
    query.add_argument("--limit", type=int, default=100)
    query.add_argument("--offset", type=int, default=0)

    coverage = sub.add_parser("coverage", help="measure explicit heartbeat schedule coverage")
    coverage.add_argument("--db", required=True)
    coverage.add_argument("--source", action="append", required=True, help="expected source; repeat for multiple sources")
    coverage.add_argument("--event-type", required=True, help="heartbeat event type to count")
    coverage.add_argument("--interval-seconds", type=int, required=True, help="expected heartbeat interval")
    coverage.add_argument("--start", required=True, help="inclusive ISO-8601 analysis window start")
    coverage.add_argument("--end", required=True, help="exclusive ISO-8601 analysis window end")

    deficit = sub.add_parser("deficit", help="compare event volume with explicit historical baseline windows")
    deficit.add_argument("--db", required=True)
    deficit.add_argument("--source", action="append", required=True, help="expected source; repeat for multiple sources")
    deficit.add_argument("--event-type", action="append", required=True, help="event category; repeat for multiple categories")
    deficit.add_argument("--baseline-window", action="append", required=True, help="half-open START/END window; repeat for historical samples")
    deficit.add_argument("--start", required=True, help="inclusive analysis window start")
    deficit.add_argument("--end", required=True, help="exclusive analysis window end")

    provenance = sub.add_parser("provenance", help="summarize observed subject/object relationships")
    provenance.add_argument("--db", required=True)
    provenance.add_argument("--from-entity", help="find a connectivity path from this entity")
    provenance.add_argument("--to-entity", help="find a connectivity path to this entity")
    provenance.add_argument("--max-hops", type=int, default=8)
    provenance.add_argument("--include-edges", action="store_true", help="include every observed graph edge")

    counterfactual = sub.add_parser("counterfactual", help="simulate random event dropouts and measure graph sensitivity")
    counterfactual.add_argument("--db", required=True)
    counterfactual.add_argument("--drop-rate", type=float, required=True)
    counterfactual.add_argument("--runs", type=int, default=100)
    counterfactual.add_argument("--seed", type=int, default=42)
    counterfactual.add_argument("--source", action="append", help="restrict simulation to a source; repeatable")
    counterfactual.add_argument("--event-type", action="append", help="restrict simulation to an event type; repeatable")
    counterfactual.add_argument("--since", help="inclusive event-time lower bound")
    counterfactual.add_argument("--until", help="exclusive event-time upper bound")
    return parser


def _json_line(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _write_checkpoint(path: Path, checkpoint: LedgerCheckpoint, force: bool) -> None:
    payload = json.dumps(checkpoint.to_dict(), sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    path = path.expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not force:
        # Exclusive creation avoids silently replacing an earlier trust anchor.
        with path.open("x", encoding="utf-8") as stream:
            stream.write(payload)
        return

    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False
        ) as stream:
            temporary_path = stream.name
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            try:
                os.unlink(temporary_path)
            except FileNotFoundError:
                pass


def _load_checkpoint(path: str) -> LedgerCheckpoint:
    with Path(path).expanduser().open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError("checkpoint file must contain a JSON object")
    return LedgerCheckpoint.from_mapping(value)


def _parse_window_spec(value: str) -> tuple[str, str]:
    parts = value.split("/", 1)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise ValueError("baseline window must use START/END format")
    return parts[0].strip(), parts[1].strip()


def _format_timestamp(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        ledger = EvidenceLedger(args.db)
    except (OSError, sqlite3.Error, RuntimeError) as exc:
        print(f"could not open ledger: {exc}", file=sys.stderr)
        return 2

    if args.command == "ingest":
        path = Path(args.input).expanduser()
        if not path.is_file():
            print(f"input file not found: {path}", file=sys.stderr)
            return 2
        inserted = duplicates = rejected = 0
        try:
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
                    except (json.JSONDecodeError, EventValidationError, ValueError, RuntimeError, sqlite3.Error) as exc:
                        rejected += 1
                        print(f"line {number}: {exc}", file=sys.stderr)
        except OSError as exc:
            print(f"could not read input file: {exc}", file=sys.stderr)
            return 2
        print(_json_line({"inserted": inserted, "duplicates": duplicates, "rejected": rejected, "ledger_records": ledger.count()}))
        return 1 if rejected else 0

    if args.command == "verify":
        checkpoint = None
        if args.checkpoint:
            try:
                checkpoint = _load_checkpoint(args.checkpoint)
            except (OSError, json.JSONDecodeError, ValueError) as exc:
                print(f"invalid checkpoint file: {exc}", file=sys.stderr)
                return 2
        result = ledger.verify(checkpoint)
        print(_json_line({"valid": result.valid, "records_checked": result.records_checked, "error": result.error}))
        return 0 if result.valid else 1

    if args.command == "checkpoint":
        if args.db != ":memory:" and Path(args.db).expanduser().resolve() == Path(args.output).expanduser().resolve():
            print("checkpoint output must not overwrite the ledger database", file=sys.stderr)
            return 2
        try:
            checkpoint = ledger.create_checkpoint()
            _write_checkpoint(Path(args.output), checkpoint, args.force)
        except (OSError, LedgerError, ValueError) as exc:
            print(f"could not write checkpoint: {exc}", file=sys.stderr)
            return 2
        print(_json_line({"checkpoint": str(Path(args.output).expanduser()), **checkpoint.to_dict()}))
        return 0

    if args.command == "query":
        result = ledger.verify()
        if not result.valid:
            print(f"ledger verification failed: {result.error}", file=sys.stderr)
            return 1
        if args.limit < 1:
            print("--limit must be a positive integer", file=sys.stderr)
            return 2
        if args.offset < 0:
            print("--offset must be a non-negative integer", file=sys.stderr)
            return 2
        try:
            event_type = args.event_type.strip().lower() if args.event_type is not None else None
            for record in ledger.iter_events(
                source=args.source,
                subject=args.subject,
                object_id=args.object_id,
                event_type=event_type,
                after=args.since,
                before=args.until,
                limit=args.limit,
                offset=args.offset,
            ):
                print(_json_line(record))
        except (EventValidationError, LedgerError, OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            print(f"query failed: {exc}", file=sys.stderr)
            return 1
        return 0

    if args.command == "coverage":
        result = ledger.verify()
        if not result.valid:
            print(f"ledger verification failed: {result.error}", file=sys.stderr)
            return 1
        try:
            start = parse_timestamp(args.start)
            end = parse_timestamp(args.end)
            kind = args.event_type.strip().lower()
            sources = list(dict.fromkeys(source.strip() for source in args.source))
            # Each source is explicit, so a source with no records is still
            # represented in the report rather than disappearing from analysis.
            events = chain.from_iterable(
                (record["event"] for record in ledger.iter_events(
                    source=source,
                    event_type=kind,
                    after=start,
                    before=end,
                ))
                for source in sources
            )
            summaries = analyze_heartbeat_coverage(
                events,
                expected_sources=sources,
                event_type=kind,
                window_start=start,
                window_end=end,
                interval_seconds=args.interval_seconds,
            )
        except (EventValidationError, LedgerError, OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            print(f"coverage analysis failed: {exc}", file=sys.stderr)
            return 2
        output = {
            "event_type": kind,
            "interval_seconds": args.interval_seconds,
            "window": {"start": start.isoformat().replace("+00:00", "Z"), "end": end.isoformat().replace("+00:00", "Z")},
            "sources": [summary.to_dict() for summary in summaries],
            "interpretation": "Recorded heartbeat-slot coverage only; not proof of security-event completeness or source health between heartbeats.",
        }
        print(_json_line(output))
        return 0

    if args.command == "deficit":
        result = ledger.verify()
        if not result.valid:
            print(f"ledger verification failed: {result.error}", file=sys.stderr)
            return 1
        try:
            baseline_windows = [_parse_window_spec(value) for value in args.baseline_window]
            target_start = parse_timestamp(args.start)
            target_end = parse_timestamp(args.end)
            parsed_baselines = [
                (parse_timestamp(start), parse_timestamp(end))
                for start, end in baseline_windows
            ]
            lower_bound = min([target_start, *(start for start, _ in parsed_baselines)])
            upper_bound = max([target_end, *(end for _, end in parsed_baselines)])
            estimates = estimate_rate_deficit(
                (record["event"] for record in ledger.iter_events(after=lower_bound, before=upper_bound)),
                expected_sources=args.source,
                event_types=args.event_type,
                baseline_windows=baseline_windows,
                analysis_window=(target_start, target_end),
            )
        except (EventValidationError, LedgerError, OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            print(f"deficit analysis failed: {exc}", file=sys.stderr)
            return 2
        output = {
            "analysis_window": {"start": _format_timestamp(target_start), "end": _format_timestamp(target_end)},
            "baseline_windows": [
                {"start": _format_timestamp(start), "end": _format_timestamp(end)}
                for start, end in parsed_baselines
            ],
            "method": "median of operator-selected per-hour baseline rates, scaled to the analysis window",
            "estimates": [estimate.to_dict() for estimate in estimates],
            "warning": "This baseline-relative volume comparison is not a calibrated estimator and does not prove that events were lost.",
        }
        print(_json_line(output))
        return 0

    if args.command == "provenance":
        result = ledger.verify()
        if not result.valid:
            print(f"ledger verification failed: {result.error}", file=sys.stderr)
            return 1
        if (args.from_entity is None) != (args.to_entity is None):
            print("--from-entity and --to-entity must be supplied together", file=sys.stderr)
            return 2
        try:
            graph = build_provenance_graph(ledger.iter_events())
            output = {
                "graph": graph.summary(),
                "interpretation": "Edges copy observed subject/object fields; multi-edge paths are inferred connectivity, not causal findings.",
            }
            if args.include_edges:
                output["nodes"] = list(graph.nodes)
                output["edges"] = [edge.to_dict() for edge in graph.edges]
            if args.from_entity is not None:
                path = graph.find_path(args.from_entity, args.to_entity, max_hops=args.max_hops)
                output["path"] = None if path is None else path.to_dict()
            print(_json_line(output))
        except (EventValidationError, LedgerError, OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            print(f"provenance analysis failed: {exc}", file=sys.stderr)
            return 2
        return 0

    if args.command == "counterfactual":
        result = ledger.verify()
        if not result.valid:
            print(f"ledger verification failed: {result.error}", file=sys.stderr)
            return 1
        try:
            sources = None if args.source is None else {value.strip() for value in args.source}
            if sources is not None and (not sources or "" in sources):
                raise ValueError("each source filter must be non-empty")
            event_types = None if args.event_type is None else {value.strip().lower() for value in args.event_type}
            if event_types is not None and (not event_types or "" in event_types):
                raise ValueError("each event-type filter must be non-empty")
            selected = (
                record for record in ledger.iter_events(after=args.since, before=args.until)
                if (sources is None or record["event"]["source"] in sources)
                and (event_types is None or record["event"]["event_type"] in event_types)
            )
            summary = simulate_missingness_sensitivity(
                selected,
                dropout_rate=args.drop_rate,
                runs=args.runs,
                seed=args.seed,
            )
        except (EventValidationError, LedgerError, OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            print(f"counterfactual simulation failed: {exc}", file=sys.stderr)
            return 2
        output = {
            **summary.to_dict(),
            "source_filter": None if sources is None else sorted(sources),
            "event_type_filter": None if event_types is None else sorted(event_types),
            "time_window": {"since": args.since, "until": args.until},
        }
        print(_json_line(output))
        return 0

    print(_json_line({"records": ledger.count()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
