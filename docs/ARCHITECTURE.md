# ECHO-TRACE Architecture

## Status

This describes the implemented local prototype. It is not a deployment architecture or a claim of production readiness. Runtime code uses only the Python standard library.

## Components and data flow

```text
JSON Lines input
      │
      ▼
cli.py ──► ingestion.py ──► normalization.py ──► models.py
                                                    │
                                                    ▼
                                             ledger.py / SQLite
                                              │       │
                               query + verify ─┘       └─ checkpoint
                                              │
                                              ▼
                                 analysis/coverage.py
```

- `models.py` defines `SecurityEvent`, timestamp rules, JSON-value validation, and deterministic event serialization.
- `normalization.py` converts untrusted JSON mappings into validated events and derives stable IDs when none are supplied.
- `ingestion.py` is the small service boundary between normalized input and durable storage.
- `ledger.py` stores canonical event JSON, event digests, previous hashes, chain hashes, sequence numbers, and ingestion timestamps in SQLite. It exposes append, iteration/filtering, integrity verification, and checkpoint operations.
- `analysis/coverage.py` computes explicit heartbeat-slot coverage using an operator-supplied expected source set, event type, window, and interval. It is deterministic and does not create or infer events.
- `analysis/deficit.py` compares target event volume with median per-hour rates from user-selected, non-overlapping baseline windows. A zero baseline median is reported as not estimable.
- `analysis/provenance.py` creates observed subject-to-object edges, retains event IDs/sequences, and can return a bounded shortest connectivity path. Multi-edge paths are labelled inferred and are not causal findings.
- `analysis/counterfactual.py` uses a seeded random generator to synthetically drop event edges and measure directed reachable-pair sensitivity. It does not mutate the ledger or synthesize replacement observations.
- `analysis/benchmark.py` performs a bounded multi-rate dropout sweep with common random draws per run and empirical outcome percentiles. Those percentiles describe simulation results, not confidence intervals.
- `cli.py` exposes JSONL ingestion/export, verification, checkpointing, querying, basic record counts, coverage and baseline-relative analysis, provenance summaries, and synthetic missingness experiments.

## Ledger record and chain

For an event at sequence `n`, the event is serialized as sorted, compact JSON, then:

```text
event_hash = SHA256(canonical_event_json)
chain_hash = SHA256(f"{n}:{previous_hash}:{event_hash}")
```

The first record uses 64 zeroes as `previous_hash`. SQLite triggers prevent ordinary updates and deletes. These controls are defense-in-depth, not protection from an actor with sufficient database/host privileges.

`verify()` reads a consistent SQLite snapshot, checks contiguous sequences, event-ID consistency, canonical event serialization, event digests, previous hashes, and chain digests. Verification does not establish source authenticity, collection completeness, or truth of the event contents.

## Checkpoints

A checkpoint JSON object contains `schema_version`, `sequence`, and `head_hash`. It anchors a verified ledger prefix. Verification permits records appended after the checkpoint if the anchored prefix still matches. Checkpoint creation refuses an invalid ledger.

The format is intentionally unsigned. To provide tamper evidence against a full local database rewrite, the checkpoint must be retained somewhere with independent access controls or otherwise externally anchored. Storing it only alongside the database does not establish independence.

## Query semantics

Ledger query filters use exact normalized field matches. `after`/CLI `--since` is inclusive; `before`/CLI `--until` is exclusive. Pagination is applied after filtering, and results are returned in append sequence order rather than event-time order. The prototype scans stored records; indexes for event fields and large-scale query optimization are future work.

`export` emits only normalized event objects as JSONL, preserving event IDs for re-ingestion. It computes a SHA-256 digest over the exact newline-terminated output bytes and publishes through a temporary file. The digest is an integrity identifier for that export, not a signature or a separate anchor.

## Heartbeat coverage semantics

For each explicitly expected source, the window is partitioned into fixed slots aligned to the supplied start time. The last partial slot counts as an expected slot. A slot is considered observed if at least one record of the requested event type for that source has a timestamp in the slot. The report includes observed events, covered/missing slot counts, and consecutive missing spans.

This measures recorded heartbeat schedule coverage only. It is not a sensor-health model, event-loss estimator, attack detector, evidence-recovery mechanism, or inference about other event types. The operator must choose a valid heartbeat event type, expected source set, interval, and time window.

## Baseline-relative rate comparison

The `deficit` command counts explicit source/event-type pairs in the target window and each supplied baseline window. It converts baseline counts to hourly rates, takes the median of those rates, and scales that median to the target duration. Windows are half-open and must not overlap. Expected source/category combinations with no events in the target remain in the report.

This is an exploratory volume-deviation calculation. It does not account for seasonality, workload covariates, baseline quality, or statistical calibration. It is not a count of known-lost records; the result may be wrong if historical windows are not representative. A zero median baseline rate is reported as not estimable.

## Provenance graph and synthetic missingness

Each valid event contributes one directed edge from `subject` to `object`, with its sequence, event ID, event type, and timestamp retained. A path joins multiple observed edges and is explicitly classified as inferred connectivity. The current graph does not enforce temporal ordering, infer causality, type entities, or identify attacks.

The `counterfactual` command models independent per-event dropout using a seeded pseudo-random generator. For each run, it calculates directed reachable ordered entity pairs after synthetic edge deletion while retaining the original node set. The report compares those results with the unthinned observed graph. These are controlled simulation outcomes, not facts about telemetry loss or recovered events.

The `benchmark` command sweeps up to 21 unique dropout rates, reusing a random draw per event across rates within each run so masks are nested. It reports mean, extrema, and empirical fifth/ninety-fifth percentiles. These are descriptive simulation quantiles, not confidence intervals, and the command provides no labeled detection benchmark or ground-truth evaluation.

## Trust boundaries and persistence

Input JSON and checkpoint files are untrusted. Normalization validates the event schema before append; checkpoint loading validates its version and fields. The system runs locally and makes no network requests. The database and checkpoint storage inherit the host's filesystem and SQLite security properties.

## Future architecture (not implemented)

Further research may add workload-conditioned telemetry baselines, time-constrained provenance reasoning, richer counterfactual scenario models, calibrated uncertainty reporting, and reproducible benchmark suites. Any extension must preserve the distinction between observed events, inferred relationships, and simulated hypotheses, and must be evaluated against appropriate baselines before performance claims are made.
