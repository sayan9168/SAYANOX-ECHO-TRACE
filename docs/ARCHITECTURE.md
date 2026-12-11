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

External probability/label CSV ──► cli.py ──► analysis/calibration.py
                                       │
Explicit local advice ──► advisory.py ─┴─► loopback Ollama-compatible service
Synthetic experiment ──► experiments.py ──► analysis/deficit.py
```

- `models.py` defines `SecurityEvent`, timestamp rules, JSON-value validation, and deterministic event serialization.
- `normalization.py` converts untrusted JSON mappings into validated events and derives stable IDs when none are supplied.
- `ingestion.py` is the small service boundary between normalized input and durable storage.
- `ledger.py` stores canonical event JSON, event digests, previous hashes, chain hashes, sequence numbers, and ingestion timestamps in SQLite. It exposes append, iteration/filtering, integrity verification, and checkpoint operations.
- `analysis/coverage.py` computes explicit heartbeat-slot coverage using an operator-supplied expected source set, event type, window, and interval. It is deterministic and does not create or infer events.
- `analysis/deficit.py` compares target event volume with median per-hour rates from user-selected, non-overlapping baseline windows. An optional seeded bootstrap resamples these per-window rates and reports descriptive percentiles; a zero baseline median is reported as not estimable.
- `analysis/calibration.py` evaluates caller-supplied binary probability/label pairs with Brier score, clipped log loss, equal-width reliability bins, ECE, and MCE. It does not fit or transform a predictor.
- `analysis/provenance.py` creates observed subject-to-object edges, retains event IDs/sequences, and can return a bounded shortest connectivity path. Multi-edge paths are labelled inferred and are not causal findings.
- `analysis/counterfactual.py` uses a seeded random generator to synthetically drop event edges and measure directed reachable-pair sensitivity. It does not mutate the ledger or synthesize replacement observations.
- `analysis/benchmark.py` performs a bounded multi-rate dropout sweep with common random draws per run and empirical outcome percentiles. Those percentiles describe simulation results, not confidence intervals.
- `analysis/evidence_deficit.py` provides a bookkeeping aggregate over explicit per-stream rate-deficit outputs. It withholds totals if any requested stream is not estimable; the aggregate is not a calibrated/generalized EDE.
- `analysis/telemetry_lag.py` summarizes the signed difference between event time and ledger ingestion time by source. It reports descriptive quantiles and negative-delta counts, not true sensor/network latency.
- `experiments.py` runs a bounded synthetic experiment comparing the rate estimator with known simulator drop counts, with optional target-only workload multipliers to expose benign shift bias. It is not external validation.
- `advisory.py` optionally calls an Ollama-compatible service at a fixed loopback URL with HTTP proxies disabled and redirects refused. The service is opt-in; records and model output remain untrusted, advisory content.
- `cli.py` exposes JSONL ingestion/export, verification, checkpointing, querying, basic record counts, coverage and baseline-relative analysis, temporal and unconstrained connectivity paths with optional inter-edge gap limits, event-to-ingest lag summaries, synthetic experiments, local advisory requests, and standalone CSV evaluation of externally supplied predictions.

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

By default, a seeded bootstrap draws per-window hourly baseline rates with replacement, with each resample the same size as the supplied baseline set. It computes the empirical 5th/95th percentiles of the resampled median, using linear interpolation, then scales these endpoints to the target volume and non-negative deficit. These summaries depend entirely on the selected windows and are provided as descriptive sensitivity analysis. Each window is treated as one equally weighted resampling unit; unequal window durations, count-level sampling noise, workload changes, and temporal dependence are not modeled. They are not confidence or prediction intervals, do not establish coverage, and can be unstable with few windows. `--bootstrap-runs 0` disables them.

## Experimental evidence-deficit aggregation

The `deficit` output optionally summarizes the already-computed per-source/event-type results by summing expected counts, observed counts, and non-negative estimated shortfalls. It emits a deficit fraction only when every requested stream has a positive baseline estimate; otherwise aggregate expected and shortfall values are null to avoid silently omitting a stream. This is an aggregation of the selected windows and categories, not a generalized or calibrated estimator, probability, confidence statement, or proof of telemetry loss.

## Supplied-prediction calibration metrics

The standalone `calibration` command reads CSV rows with finite probabilities in `[0, 1]` and binary labels in `{0, 1}`. It computes the mean Brier score, binary log loss (clipped at `1e-15` for finite results), equal-width reliability bins, sample-weighted expected calibration error (ECE), and maximum calibration error (MCE). Bins are half-open except for the final bin, which includes 1; empty bins have null statistics.

This code evaluates only predictions and labels supplied by the caller. It does not load a model, fit a calibration transform, create threat probabilities, or train on the input. ECE/MCE depend on bin count and sample composition, and the CLI does not supply inferential uncertainty or validate generalization. It is therefore a reporting utility, not evidence that ECHO-TRACE predictions are calibrated or effective.

## Provenance graph and synthetic missingness

Each valid event contributes one directed edge from `subject` to `object`, with its sequence, event ID, event type, and timestamp retained. A path joins multiple observed edges and is explicitly classified as inferred connectivity. The default path does not enforce temporal ordering. An optional temporal path requires non-decreasing timestamps, supports half-open time bounds, and can cap adjacent event-time gaps; it still does not infer causality, type entities, or identify attacks. The traversal stops with an explicit error after 100,000 explored states to cap worst-case branching. The CLI exposes this using `--temporal-order`.

The `counterfactual` command models independent per-event dropout using a seeded pseudo-random generator. For each run, it calculates directed reachable ordered entity pairs after synthetic edge deletion while retaining the original node set. The report compares those results with the unthinned observed graph. These are controlled simulation outcomes, not facts about telemetry loss or recovered events.

The `benchmark` command sweeps up to 21 unique dropout rates, reusing a random draw per event across rates within each run so masks are nested. It reports mean, extrema, and empirical fifth/ninety-fifth percentiles. These are descriptive simulation quantiles, not confidence intervals, and the command provides no labeled detection benchmark or ground-truth evaluation.

## Event-time to ledger-ingest lag

The `lag` command compares each normalized event's timestamp with the ledger's `ingested_at` timestamp and groups signed deltas by source. Exact linear-interpolated quantiles are computed over at most the CLI-selected bounded record set. Negative deltas are retained rather than silently clamped. These values can reflect source clock skew, historical replay, batching, or actual delay; they do not isolate sensor/network transport latency and are not a source-health verdict.

## Trust boundaries and persistence

Input JSON, checkpoint files, calibration CSVs, and model responses are untrusted. Normalization validates the event schema before append; checkpoint loading validates its version and fields; CSV evaluation validates row widths, probability bounds, and binary labels. Core ledger and analysis commands make no network requests. Only the explicit `advise` command opens an HTTP connection, pinned to loopback `127.0.0.1:11434`, with environment proxies disabled and redirects refused; this is still a trust boundary with the local model service. The database and checkpoint storage inherit the host's filesystem and SQLite security properties.

## Future architecture (not implemented)

Further research may add workload-conditioned telemetry baselines, time-constrained provenance reasoning, richer counterfactual scenario models, model-calibrated and inferential uncertainty reporting, and reproducible benchmark suites. Any extension must preserve the distinction between observed events, inferred relationships, and simulated hypotheses, and must be evaluated against appropriate baselines before performance claims are made.
