"""Command-line interface for the ECHO-TRACE evidence ledger."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from datetime import datetime
from itertools import chain
from pathlib import Path
from typing import Sequence

from .analysis import (
    CalibrationMetrics,
    aggregate_evidence_deficit,
    analyze_heartbeat_coverage,
    benchmark_missingness_sweep,
    build_provenance_graph,
    estimate_rate_deficit,
    evaluate_binary_calibration,
    simulate_missingness_sensitivity,
    summarize_telemetry_lag,
)
from .advisory import AdvisoryError, request_local_advice
from .experiments import run_synthetic_deficit_sweep
from .ingestion import ingest_mapping
from .ledger import EvidenceLedger, LedgerCheckpoint, LedgerError
from .models import EventValidationError, parse_timestamp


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

    export = sub.add_parser("export", help="export normalized events as re-ingestable JSON Lines")
    export.add_argument("--db", required=True)
    export.add_argument("--output", required=True)
    export.add_argument("--source")
    export.add_argument("--event-type")
    export.add_argument("--since", help="inclusive event-time lower bound")
    export.add_argument("--until", help="exclusive event-time upper bound")
    export.add_argument("--force", action="store_true", help="replace an existing export file")

    stats = sub.add_parser("stats", help="show ledger record count")
    stats.add_argument("--db", required=True)

    lag = sub.add_parser("lag", help="summarize event-time to ledger-ingestion timestamp differences")
    lag.add_argument("--db", required=True)
    lag.add_argument("--since", help="inclusive event-time lower bound")
    lag.add_argument("--until", help="exclusive event-time upper bound")
    lag.add_argument("--limit", type=int, default=100000, help="maximum analyzed records (1 to 100000)")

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
    deficit.add_argument(
        "--bootstrap-runs",
        type=int,
        default=1000,
        help="resamples of baseline-window rates per estimate (0 disables)",
    )
    deficit.add_argument("--seed", type=int, default=42, help="deterministic bootstrap resampling seed")

    provenance = sub.add_parser("provenance", help="summarize observed subject/object relationships")
    provenance.add_argument("--db", required=True)
    provenance.add_argument("--from-entity", help="find a connectivity path from this entity")
    provenance.add_argument("--to-entity", help="find a connectivity path to this entity")
    provenance.add_argument("--max-hops", type=int, default=8)
    provenance.add_argument("--temporal-order", action="store_true", help="require non-decreasing event timestamps for paths")
    provenance.add_argument("--since", help="inclusive path event-time lower bound (requires --temporal-order)")
    provenance.add_argument("--until", help="exclusive path event-time upper bound (requires --temporal-order)")
    provenance.add_argument("--max-gap-seconds", type=float, help="maximum event-time gap between consecutive edges (requires --temporal-order)")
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

    benchmark = sub.add_parser("benchmark", help="sweep multiple simulated dropout rates")
    benchmark.add_argument("--db", required=True)
    benchmark.add_argument("--drop-rate", action="append", type=float, required=True, help="dropout rate; repeat up to 21 values")
    benchmark.add_argument("--runs", type=int, default=100)
    benchmark.add_argument("--seed", type=int, default=42)
    benchmark.add_argument("--source", action="append", help="restrict to a source; repeatable")
    benchmark.add_argument("--event-type", action="append", help="restrict to an event type; repeatable")
    benchmark.add_argument("--since", help="inclusive event-time lower bound")
    benchmark.add_argument("--until", help="exclusive event-time upper bound")

    synthetic = sub.add_parser(
        "synthetic-experiment",
        help="run a reproducible synthetic deficit-estimator behavior experiment",
    )
    synthetic.add_argument("--drop-rate", action="append", type=float, required=True, help="simulated dropout rate; repeat up to 21 values")
    synthetic.add_argument("--runs", type=int, default=100)
    synthetic.add_argument("--seed", type=int, default=42)
    synthetic.add_argument("--baseline-events", type=int, default=20, help="constant count in each of three synthetic baseline windows")
    synthetic.add_argument("--target-events", type=int, default=20, help="target-window volume under multiplier 1.0, before dropout")
    synthetic.add_argument("--workload-multiplier", type=float, default=1.0, help="target-only benign workload change (0 to 5) before simulated dropout")

    advise = sub.add_parser(
        "advise",
        help="explicitly ask a loopback-only local Ollama model for human-reviewed advice",
    )
    advise.add_argument("--db", required=True)
    advise.add_argument("--question", required=True)
    advise.add_argument("--model", required=True, help="model identifier already available to local Ollama")
    advise.add_argument("--limit", type=int, default=25, help="maximum event records sent (1 to 100)")
    advise.add_argument("--since", help="inclusive event-time lower bound")
    advise.add_argument("--until", help="exclusive event-time upper bound")

    calibration = sub.add_parser(
        "calibration", help="evaluate supplied binary probabilities against CSV labels"
    )
    calibration.add_argument(
        "--input", required=True, help="CSV containing probability and label columns"
    )
    calibration.add_argument("--bins", type=int, default=10, help="equal-width reliability bins, from 1 to 100")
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


def _write_event_export(
    ledger: EvidenceLedger,
    path: Path,
    *,
    force: bool,
    source: str | None = None,
    event_type: str | None = None,
    since: str | None = None,
    until: str | None = None,
) -> dict[str, object]:
    """Write normalized event JSONL atomically and return an output digest."""
    path = path.expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    count = 0
    first_sequence: int | None = None
    last_sequence: int | None = None
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "wb", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False
        ) as stream:
            temporary_path = stream.name
            for record in ledger.iter_events(
                source=source,
                event_type=event_type,
                after=since,
                before=until,
            ):
                event_line = json.dumps(
                    record["event"], sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
                )
                encoded = (event_line + "\n").encode("utf-8")
                stream.write(encoded)
                digest.update(encoded)
                count += 1
                sequence = int(record["sequence"])
                if first_sequence is None:
                    first_sequence = sequence
                last_sequence = sequence
            stream.flush()
            os.fsync(stream.fileno())

        if force:
            os.replace(temporary_path, path)
            temporary_path = None
        else:
            # Linking a same-directory temporary file publishes it atomically
            # without replacing an existing export.
            os.link(temporary_path, path)
            os.unlink(temporary_path)
            temporary_path = None
    finally:
        if temporary_path is not None:
            try:
                os.unlink(temporary_path)
            except FileNotFoundError:
                pass

    return {
        "output": str(path),
        "exported_records": count,
        "sha256": digest.hexdigest(),
        "first_sequence": first_sequence,
        "last_sequence": last_sequence,
    }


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


def _evaluate_calibration_csv(path: Path, bin_count: int) -> CalibrationMetrics:
    with path.expanduser().open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames is None:
            raise ValueError("calibration CSV requires a header row")
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("calibration CSV headers must be unique")
        missing = {"probability", "label"} - set(reader.fieldnames)
        if missing:
            raise ValueError(f"calibration CSV is missing column(s): {', '.join(sorted(missing))}")

        def observations():
            for row_number, row in enumerate(reader, 2):
                if None in row:
                    raise ValueError(f"CSV row {row_number} has more fields than the header")
                if any(value is None for value in row.values()):
                    raise ValueError(f"CSV row {row_number} has fewer fields than the header")
                if all(not str(value).strip() for value in row.values()):
                    continue
                probability_text = row.get("probability")
                label_text = row.get("label")
                if probability_text is None or not probability_text.strip():
                    raise ValueError(f"CSV row {row_number}: probability is required")
                if label_text is None or not label_text.strip():
                    raise ValueError(f"CSV row {row_number}: label is required")
                try:
                    probability = float(probability_text)
                    label = int(label_text)
                except ValueError as exc:
                    raise ValueError(
                        f"CSV row {row_number}: probability must be numeric and label must be 0 or 1"
                    ) from exc
                yield probability, label

        return evaluate_binary_calibration(observations(), bin_count=bin_count)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "calibration":
        try:
            report = _evaluate_calibration_csv(Path(args.input), args.bins)
        except (OSError, csv.Error, ValueError) as exc:
            print(f"calibration evaluation failed: {exc}", file=sys.stderr)
            return 2
        print(_json_line(report.to_dict()))
        return 0
    if args.command == "synthetic-experiment":
        try:
            report = run_synthetic_deficit_sweep(
                dropout_rates=args.drop_rate,
                runs=args.runs,
                seed=args.seed,
                baseline_events_per_window=args.baseline_events,
                target_events=args.target_events,
                workload_multiplier=args.workload_multiplier,
            )
        except (ValueError, RuntimeError) as exc:
            print(f"synthetic experiment failed: {exc}", file=sys.stderr)
            return 2
        print(_json_line(report))
        return 0
    try:
        ledger = EvidenceLedger(args.db)
    except (OSError, sqlite3.Error, RuntimeError) as exc:
        print(f"could not open ledger: {exc}", file=sys.stderr)
        return 2

    if args.command == "lag":
        if isinstance(args.limit, bool) or not 1 <= args.limit <= 100000:
            print("--limit must be between 1 and 100000", file=sys.stderr)
            return 2
        integrity = ledger.verify()
        if not integrity.valid:
            print(f"ledger verification failed: {integrity.error}", file=sys.stderr)
            return 1
        try:
            records = list(ledger.iter_events(after=args.since, before=args.until, limit=args.limit + 1))
            if len(records) > args.limit:
                raise ValueError("record limit exceeded; narrow the time window or increase --limit")
            report = summarize_telemetry_lag(records)
        except (EventValidationError, LedgerError, OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            print(f"telemetry lag analysis failed: {exc}", file=sys.stderr)
            return 2
        print(_json_line(report.to_dict()))
        return 0

    if args.command == "advise":
        if isinstance(args.limit, bool) or not 1 <= args.limit <= 100:
            print("--limit must be between 1 and 100", file=sys.stderr)
            return 2
        integrity = ledger.verify()
        if not integrity.valid:
            print(f"ledger verification failed: {integrity.error}", file=sys.stderr)
            return 1
        try:
            records = [
                record["event"]
                for record in ledger.iter_events(after=args.since, before=args.until, limit=args.limit)
            ]
            advice = request_local_advice(
                records,
                question=args.question,
                model=args.model,
            )
        except (AdvisoryError, EventValidationError, LedgerError, OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            print(f"local advisory request failed: {exc}", file=sys.stderr)
            return 2
        print(_json_line({
            "model": args.model,
            "records_sent": len(records),
            "delivery_scope": "loopback-only local service; HTTP proxies disabled",
            "advisory": advice,
            "warning": "Model output is untrusted advisory text; review manually. Never execute generated commands or treat this as a verified finding.",
        }))
        return 0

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

    if args.command == "export":
        if args.db != ":memory:" and Path(args.db).expanduser().resolve() == Path(args.output).expanduser().resolve():
            print("export output must not overwrite the ledger database", file=sys.stderr)
            return 2
        result = ledger.verify()
        if not result.valid:
            print(f"ledger verification failed: {result.error}", file=sys.stderr)
            return 1
        if args.event_type is not None and not args.event_type.strip():
            print("--event-type must be non-empty", file=sys.stderr)
            return 2
        try:
            metadata = _write_event_export(
                ledger,
                Path(args.output),
                force=args.force,
                source=args.source,
                event_type=args.event_type.strip().lower() if args.event_type is not None else None,
                since=args.since,
                until=args.until,
            )
        except (EventValidationError, LedgerError, OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            print(f"export failed: {exc}", file=sys.stderr)
            return 2
        print(_json_line({**metadata, "source_filter": args.source, "event_type_filter": args.event_type}))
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
                bootstrap_runs=args.bootstrap_runs,
                seed=args.seed,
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
            "bootstrap": {
                "runs": args.bootstrap_runs,
                "seed": args.seed,
                "percentiles": [5, 95],
                "resampling_unit": "per-window hourly baseline rates sampled with replacement",
                "resample_size": "number of baseline windows for each source/event-type estimate",
                "percentile_method": "linear interpolation of sorted bootstrap estimates",
            },
            "estimates": [estimate.to_dict() for estimate in estimates],
            "experimental_evidence_deficit_summary": aggregate_evidence_deficit(estimates).to_dict(),
            "warning": (
                "This baseline-relative volume comparison is not calibrated and does not prove events were lost. "
                "Bootstrap percentiles are descriptive sensitivity intervals, not confidence or prediction intervals."
            ),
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
        if (args.since is not None or args.until is not None or args.max_gap_seconds is not None) and not args.temporal_order:
            print("--since, --until, and --max-gap-seconds require --temporal-order", file=sys.stderr)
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
                if args.temporal_order:
                    path = graph.find_temporal_path(
                        args.from_entity, args.to_entity, max_hops=args.max_hops,
                        since=args.since, until=args.until,
                        max_gap_seconds=args.max_gap_seconds,
                    )
                else:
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

    if args.command == "benchmark":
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
            report = benchmark_missingness_sweep(
                selected,
                dropout_rates=args.drop_rate,
                runs=args.runs,
                seed=args.seed,
            )
        except (EventValidationError, LedgerError, OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            print(f"benchmark failed: {exc}", file=sys.stderr)
            return 2
        output = {
            **report.to_dict(),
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
