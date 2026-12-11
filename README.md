# SAYANOX ECHO-TRACE

**Evidence-Completeness-Aware Threat Reasoning**

An experimental, software-only cybersecurity research system for normalized event ingestion, tamper-evident evidence storage, explicit telemetry schedule-coverage analysis, provenance-oriented investigation, and uncertainty-aware reasoning.

> **Research status:** Early prototype. This release provides a normalized event model, an append-only hash-chained SQLite ledger, portable checkpoints, filtered queries, re-ingestable JSONL export, heartbeat coverage, baseline-relative event-volume estimates with descriptive resampling summaries, observed-event provenance graphs, synthetic missingness analysis, a reproducible dropout-rate sweep, evaluation metrics for user-supplied binary probabilities and labels, an experimental aggregate deficit summary, temporally ordered connectivity paths, a seeded synthetic estimator experiment, and an explicit loopback-only local advisory interface. These are explainable research utilities—not a validated intrusion detector, causal reconstruction engine, calibrated EDE or predictor, or proof that security events were lost. The calibration evaluator does not fit or transform predictions; bootstrap percentiles are sensitivity summaries, not confidence or prediction intervals. UAAR and scientifically validated conclusions remain future work.

## Research problem

Security monitoring systems reason from partial observations. Events can be absent because of sensor downtime, dropped messages, filtering, queue overflow, clock errors, workload changes, or deliberate interference. An absent event is not proof that the event did not occur.

ECHO-TRACE investigates how evidence quality and uncertainty can be represented explicitly, and how missing telemetry may affect downstream threat assessments. This repository does not claim scientific validation, novelty, or operational effectiveness.

## Included features

- Strict normalization of JSON security events, UTC timestamps, and deterministic canonical serialization.
- SQLite-backed append-only evidence ledger with SHA-256 event digests and a hash chain.
- Idempotent ingestion and detection of conflicting reuse of an event identifier.
- Integrity verification, including record-to-event identifier consistency.
- Portable SHA-256 checkpoints for anchoring a verified ledger prefix outside the database.
- JSONL queries with exact source, entity, event-type, time-range, and pagination filters; re-ingestable event export includes a SHA-256 file digest.
- Explicit heartbeat schedule coverage per operator-supplied source and time window, including missing-slot intervals.
- Baseline-relative event-volume estimates using operator-selected historical windows and per-source/event-type rates, with seeded resampling sensitivity summaries over baseline-window rates.
- CSV-based evaluation of externally supplied binary probabilities and labels using Brier score, clipped log loss, equal-width reliability bins, ECE, and MCE; no predictor is fitted or calibrated.
- Provenance graph edges that retain observed event IDs, plus clearly labelled inferred connectivity paths.
- Seeded synthetic event-drop simulations that measure directed graph reachability sensitivity without changing ledger data.
- Repeatable multi-rate dropout sweeps with empirical outcome percentiles and paired random draws.
- An experimental aggregate evidence-deficit summary across explicitly selected source/event-type streams; incomplete totals remain null when any stream has a zero-rate baseline.
- Temporal-order-constrained connectivity paths, half-open event-time bounds, and optional maximum inter-edge time gaps, without causal claims.
- Per-source event-time-to-ledger-ingest lag summaries with percentile and future-timestamp statistics; these are clock-sensitive descriptive values, not transport latency.
- A seeded synthetic constant-rate deficit experiment that compares estimated shortfall with known simulator drop counts; it is not external validation.
- Explicit opt-in advisory requests to a loopback-only local Ollama-compatible service, with proxy use disabled, bounded event context, and output marked untrusted.
- Local-only CLI, standard-library runtime dependencies, and automated tests.

## Not implemented

- Production endpoint monitoring, trusted sensor attestation, or kernel-level collection.
- A calibrated/generalized evidence-deficit estimator or validated intrusion-detection model. The added aggregate is only a transparent sum of baseline-relative shortfalls; the median-rate comparison remains exploratory and its bootstrap percentiles are descriptive sensitivity summaries, not inferential uncertainty.
- Causal provenance reasoning, attack-path detection, or counterfactual event reconstruction. The graph paths are connectivity-only; the missingness feature only deletes records in simulation.
- Recovery of genuinely missing events or proof that a quiet source is unhealthy.
- Automatic containment, blocking, remediation, or destructive response.
- Externally signed checkpoints, protected key management, or remote checkpoint storage.
- Bundled ground-truth labelled datasets, a fitted/calibrated predictor, or validated evaluation and benchmark results. The calibration command only evaluates user-supplied prediction/label pairs.
- Demonstrated novelty, patentability, or superiority over existing systems.

Counterfactual events, if later implemented, must be explicitly labelled as simulated hypotheses and never represented as observed facts.

## Quick start

Requires Python 3.10 or newer.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest
```

Create `events.jsonl` with one JSON object per line:

```json
{"timestamp":"2026-01-01T10:00:00Z","source":"host-1","subject":"proc:42","object":"file:/tmp/demo","event_type":"file.write","attributes":{"bytes":12}}
{"timestamp":"2026-01-01T10:01:00Z","source":"host-1","subject":"sensor","object":"collector","event_type":"telemetry.heartbeat"}
```

Ingest, inspect, and verify:

```sh
echotrace ingest --db ./echotrace.db --input ./events.jsonl
echotrace stats --db ./echotrace.db
echotrace query --db ./echotrace.db --source host-1 --since 2026-01-01T00:00:00Z
echotrace verify --db ./echotrace.db
```

Without installing the console script:

```sh
PYTHONPATH=src python -m echotrace.cli verify --db ./echotrace.db
```

## CLI features

### Query events

`query` writes one JSON object per matching ledger row to stdout. The result includes the normalized event, its sequence, event digest, chain digest, and ingestion time. Filters are exact matches (event type is lowercased), `--since` is inclusive, `--until` is exclusive, and results remain in append order.

```sh
echotrace query --db ./echotrace.db \
  --source host-1 --event-type file.write \
  --since 2026-01-01T00:00:00Z --until 2026-01-02T00:00:00Z \
  --limit 100 --offset 0
```

### Export normalized events

`export` writes the normalized event objects—not ledger envelopes—as JSON Lines, so the file can be ingested into another local ledger. It reports the exported count and SHA-256 digest of the exact output bytes. Existing files are protected unless `--force` is supplied; source, event-type, and time filters are available.

```sh
echotrace export --db ./echotrace.db --output ./events-export.jsonl
echotrace ingest --db ./restored.db --input ./events-export.jsonl
```

The export checksum identifies the output bytes but is not a signature or an independent trust anchor. Keep the file and any retained digest under appropriate access controls.

### Heartbeat schedule coverage

Only run this report when the chosen event type represents a heartbeat with a known expected interval. Supply every source expected in the analysis window; a source with no matching records is included in the result. Windows are half-open (`[start, end)`), slots are aligned to `--start`, and a final partial slot counts as one slot.

```sh
echotrace coverage --db ./echotrace.db \
  --source host-1 --source host-2 \
  --event-type telemetry.heartbeat --interval-seconds 60 \
  --start 2026-01-01T10:00:00Z --end 2026-01-01T11:00:00Z
```

The report provides expected and observed slots, a fraction, and compressed missing intervals. It means only that no matching heartbeat record was found in a scheduled slot. It does **not** imply that a security event was missed, establish why a heartbeat is absent, or prove source health between heartbeats. The source list and expected interval are operator-supplied assumptions, not learned values.

### Baseline-relative event-volume estimate

`deficit` compares the target-window event count with the median per-hour rates from one or more user-selected historical windows. Each source and event type must be specified, so expected sources/categories with zero target records remain visible. Baseline windows must be disjoint from each other and from the target window; rates are scaled to the target duration.

```sh
echotrace deficit --db ./echotrace.db \
  --source host-1 --event-type file.write \
  --baseline-window 2026-01-01T00:00:00Z/2026-01-01T01:00:00Z \
  --baseline-window 2026-01-01T01:00:00Z/2026-01-01T03:00:00Z \
  --start 2026-01-01T03:00:00Z --end 2026-01-01T05:00:00Z
```

The output reports baseline rates, expected volume, observed volume, and a non-negative estimated shortfall. A zero median baseline rate produces “not estimable,” not a fabricated zero-deficit conclusion. Baseline choice, workload shifts, seasonality, and sampling quality affect the result. This is a transparent rate comparison, not a calibrated statistical model or evidence that any particular events went missing.

By default, the command also resamples the selected baseline-window hourly rates with replacement (`--bootstrap-runs 1000 --seed 42`) and reports empirical 5th/95th percentiles for the median rate and derived expected/deficit counts. Set `--bootstrap-runs 0` to disable resampling. Each resample contains the same number of rates as the selected baseline windows; percentile endpoints use linear interpolation. These are descriptive sensitivity summaries over operator-selected windows—not confidence or prediction intervals. Each window is treated as an equally weighted resampling unit, regardless of duration; the method does not model count-level sampling noise, dependence between windows, workload shifts, seasonality, or baseline representativeness. Intervals from very few windows are especially unstable.

#### Experimental aggregate summary

The `deficit` report also contains `experimental_evidence_deficit_summary`: an unweighted total of the per-stream expected counts and non-negative shortfalls for the explicitly requested source/event-type pairs. It is emitted only when every requested stream has a positive baseline rate; if any stream is inestimable, aggregate expected/shortfall totals are `null` rather than presenting a partial sum as complete. The accompanying fraction is shortfall divided by expected count. This bookkeeping summary is not a generalized/calibrated EDE, an event-loss probability, or proof of missing records.

### Evaluate supplied probability predictions

`calibration` evaluates already-produced binary probabilities against supplied binary labels in a CSV file. The required, case-sensitive columns are `probability` (a finite number from 0 to 1) and `label` (0 or 1); additional well-formed columns are ignored.

```csv
probability,label
0.03,0
0.82,1
0.41,0
0.76,1
```

```sh
echotrace calibration --input ./predictions.csv --bins 10
```

The report contains the Brier score, binary log loss (probabilities clipped at `1e-15` for finite arithmetic), expected and maximum calibration error (ECE/MCE), and an equal-width reliability table. Bins use `[lower, upper)` boundaries, except that the last bin includes probability 1; empty-bin statistics are `null`. ECE/MCE depend on the chosen bin count and finite labeled sample. This command does not load, fit, train, or calibrate a predictor, estimate prediction uncertainty, or validate threat-detection quality. Use labels and predictions from an appropriately designed evaluation; a metric on user-provided rows is not evidence of generalization.

### Provenance graph

Each event contributes a directed subject-to-object edge that retains its sequence and event ID. Request a summary, include edges, or find a bounded shortest connectivity path:

```sh
echotrace provenance --db ./echotrace.db --include-edges
echotrace provenance --db ./echotrace.db --from-entity proc:42 --to-entity net:example.test:443 --max-hops 8
```

The individual edges are copied from observed records. A multi-edge path is labelled as an inferred connectivity path: it does not establish chronology, causality, attack activity, or event completeness. Add `--temporal-order` to require non-decreasing event timestamps along a path; optional `--since`/`--until` bounds are half-open and only filter eligible edges. `--max-gap-seconds` can additionally bound each adjacent event-time gap. Temporal consistency does not establish causality.

```sh
echotrace provenance --db ./echotrace.db --from-entity proc:42 --to-entity net:example.test:443 \
  --temporal-order --max-hops 8 --max-gap-seconds 300
```

The bounded-gap option only filters paths according to the chosen operator threshold; it does not establish that events are causally related.

### Event timestamp to ledger-ingest lag

`lag` reports `ingested_at - event.timestamp` in seconds, per source, including minimum, median, 95th percentile, maximum, and negative-delta counts. The report is bounded to 100,000 records by default; narrow the event-time window with `--since`/`--until` if needed.

```sh
echotrace lag --db ./echotrace.db --since 2026-01-01T00:00:00Z --until 2026-01-02T00:00:00Z
```

This measures only a difference between the event timestamp and this ledger's ingest timestamp. It is not sensor delivery/network latency; source clock skew, buffering, and historical replay may dominate the values. Negative deltas indicate the event timestamp is later than ledger ingestion, not necessarily a sensor fault.

### Synthetic missingness sensitivity

The counterfactual command applies seeded, independent event-level dropout to an in-memory graph and reports how directed entity reachability changes. It never edits ledger data or creates replacement events.

```sh
echotrace counterfactual --db ./echotrace.db --drop-rate 0.2 --runs 100 --seed 42
```

Optional source, event-type, and time filters narrow the simulated dataset. The result is marked `simulated_missingness`; it measures sensitivity under the selected synthetic dropout assumption, not a probability that records were actually lost and not an attack score. Repeating a run with the same ledger, filters, and seed produces the same result.

### Dropout-rate benchmark sweep

`benchmark` extends the single-rate simulation into a reproducible sweep. Repeat `--drop-rate` for each value; up to 21 unique rates between zero and one are accepted. The same random draw per event is reused across rates in each run to make comparisons less noisy. Results include mean, min/max, and empirical fifth/ninety-fifth percentile connectivity values.

```sh
echotrace benchmark --db ./echotrace.db \
  --drop-rate 0 --drop-rate 0.1 --drop-rate 0.25 --drop-rate 0.5 --drop-rate 1 \
  --runs 100 --seed 42
```

These percentiles describe the configured simulations; they are **not** confidence intervals, detection metrics, or estimates of real-world telemetry loss. No ground-truth attack labels are provided by this benchmark.

### Synthetic deficit experiment

`synthetic-experiment` exercises the rate-deficit calculation on a deterministic simulator with three equal one-hour baseline windows. It reports mean known synthetic drops, estimated shortfall, signed error, and absolute error across repeated runs. `--workload-multiplier` changes target-window event volume before dropout, so a benign workload decrease can create an apparent shortfall and an increase can mask actual drops.

```sh
echotrace synthetic-experiment --drop-rate 0 --drop-rate 0.1 --drop-rate 0.5 --drop-rate 1 --runs 100 --seed 42
echotrace synthetic-experiment --drop-rate 0 --workload-multiplier 0.5 --runs 100 --seed 42
```

At the default workload multiplier, if `--target-events` equals `--baseline-events`, the simulator matches the simple baseline assumption and is only an implementation-level check. Non-unit volume ratios deliberately test benign workload changes; those runs illustrate where a baseline-relative volume estimate can report a shortfall despite no drops, or miss drops after a workload increase. Neither mode represents real telemetry or external validation; all outputs are simulated, not benchmark claims.

### Local advisory model (optional)

The `advise` command is explicit opt-in and supports a local Ollama-compatible model at the fixed loopback address `127.0.0.1:11434`. It verifies the ledger, selects at most 100 normalized event records, disables HTTP proxies, refuses HTTP redirects, and sends a bounded payload to that local service only. A model must already be available locally.

```sh
echotrace advise --db ./echotrace.db --model llama3.2 --question "What evidence should an analyst review next?" --limit 25
```

The model output is untrusted advisory text: review it manually and never execute generated commands. The prompt treats event fields as untrusted data and asks the model not to claim causality, event loss, or compromise. The local service itself is outside ECHO-TRACE's trust boundary; verify its configuration and do not use this command if the service is not controlled by you. No hosted provider or remote endpoint is supported.

### External ledger checkpoints

Create a checkpoint after verifying that the database is intact:

```sh
echotrace checkpoint --db ./echotrace.db --output /secure/offline/echotrace-checkpoint.json
echotrace verify --db ./echotrace.db --checkpoint /secure/offline/echotrace-checkpoint.json
```

A checkpoint records the sequence number and chain hash for a ledger prefix. Verification checks both the complete local chain and the anchored prefix; appending later events is allowed. Keep a copy in storage with protection independent of the database. A checkpoint stored beside the database under the same controls can be modified along with it and provides no independent trust anchor. Checkpoints are not signed, and file-system permissions/backups are outside this prototype's guarantees.

## Event schema

| Field | Required | Meaning |
|---|---:|---|
| `timestamp` | yes | ISO-8601 timestamp with timezone |
| `source` | yes | Sensor or event-source identifier |
| `subject` | yes | Initiating entity, such as a process |
| `object` | yes | Target entity, such as a file or network endpoint |
| `event_type` | yes | Event category |
| `attributes` | no | Event-specific JSON object |
| `event_id` | no | Stable caller-supplied ID; otherwise deterministically generated |

Timestamps without a timezone are rejected to avoid ambiguous ordering.

## Integrity model and limitations

Each record stores a SHA-256 digest of canonical event JSON and a chain digest that commits to the previous ledger record. SQLite triggers reject ordinary update and delete statements. Verification detects many forms of accidental or unauthorized modification. A checkpoint can make changes to an already-anchored prefix detectable if the checkpoint is protected independently.

A local hash chain does **not** prove that all events were collected, that a sensor was trustworthy, or that an attacker could not rewrite the entire database and recompute the chain. Stronger guarantees require externally protected checkpoints, protected signing keys, trusted collection, and independent monitoring.

## Research plan

1. Phase 0 — Research foundation: initial literature map, hypotheses, and threat model; systematic prior-art review remains.
2. Phase 1 — Evidence ledger: implemented.
3. Phase 2 — Evidence completeness: initial heartbeat coverage, median-rate deviation, and an experimental aggregate bookkeeping summary implemented; calibrated/generalized EDE remains planned.
4. Phase 3 — Provenance: observed-edge graph, connectivity paths, and non-decreasing-time constrained paths implemented; causal reasoning remains planned.
5. Phase 4 — Counterfactual analysis: seeded synthetic dropout sensitivity implemented; counterfactual event reconstruction remains planned.
6. Phase 5 — Uncertainty and calibration reporting: descriptive resampling sensitivity summaries and metrics for externally supplied binary predictions are implemented; predictor calibration, inferential uncertainty, and validated EDE reporting remain planned.
7. Phase 6 — Benchmarking and ablation studies: deterministic missingness sweeps and synthetic deficit-estimator experiments with optional workload shifts implemented; external datasets, labelled baselines, and validated ablations remain planned.

See `docs/` for architecture, threat model, and research materials; see `CHANGELOG.md` for release history.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, testing, data handling, and research-reporting guidance.

## Responsible research

Use only systems and datasets you own or are explicitly authorized to analyze. This project is designed for defensive monitoring, offline experiments, and reproducible research.

## License

Apache License 2.0. See `LICENSE`.

## Citation

A formal research paper has not yet been published. Do not cite this prototype as a peer-reviewed result. Citation metadata is provided for software identification.
