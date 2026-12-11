# Changelog

## 0.6.0 — Experimental aggregate, temporal paths, synthetic evaluation, and local advice

- Added an experimental aggregate of per-stream baseline-relative deficits; aggregate totals are withheld if any selected stream is inestimable.
- Added per-source event-time-to-ledger-ingest lag quantiles and negative-delta counts, with explicit clock-skew and transport-latency caveats.
- Added optional maximum inter-edge time-gap constraints to temporally ordered connectivity paths.
- Added non-decreasing-timestamp provenance paths with half-open time bounds; paths remain connectivity inferences, not causal findings.
- Added seeded, bounded synthetic deficit-estimator experiments comparing estimated shortfalls with known simulated drops, including optional benign workload shifts to expose baseline bias; no external-validation claims are made.
- Added explicit opt-in advisory requests to a fixed loopback-only Ollama-compatible service, with proxy discovery disabled, bounded inputs, and untrusted-output warnings.
- Added unit, malformed-input, deterministic experiment, and CLI tests; expanded research, architecture, and threat-model documentation.

## 0.5.0 — Descriptive uncertainty and calibration metrics

- Added deterministic resampling sensitivity intervals for baseline-rate, expected-count, and estimated-deficit summaries.
- Added a standalone CSV evaluator for caller-supplied binary predictions and labels, with Brier score, clipped log loss, reliability bins, ECE, and MCE.
- Clarified that baseline bootstrap percentiles are not confidence/prediction intervals and that the calibration evaluator does not fit a model or validate ECHO-TRACE threat predictions.
- Added unit, malformed-input, and CLI tests for uncertainty reporting and probability metrics.

## 0.4.0 — Reproducible experiments and export

- Added re-ingestable normalized JSONL export with SHA-256 digest, record/sequence summary, atomic publishing, and overwrite protection.
- Added bounded multi-rate dropout benchmark sweeps with paired seeded random draws and empirical outcome percentiles.
- Documented that simulation percentiles are descriptive, not confidence intervals or real-world loss estimates.
- Added export and benchmark CLI/integration tests; retained all v0.3 analysis features.

## 0.3.0 — Evidence analysis and simulation foundations

- Added a transparent baseline-rate event-volume deviation estimator over explicit, non-overlapping historical windows.
- Added observed subject-to-object provenance graphs with event references and bounded connectivity-path queries.
- Added seeded synthetic event-drop sensitivity simulations that do not mutate the ledger or fabricate observations.
- Expanded CLI coverage for deficit, provenance, and counterfactual analysis; all analysis commands verify the ledger first.
- Added explicit evidence-class labels, interpretation warnings, analysis documentation, and unit/CLI integration tests.
- Retained all 0.2.0 checkpoint, filtered-query, heartbeat-coverage, and integrity improvements.

## 0.2.0 — Ledger analysis and checkpointing

- Added portable SHA-256 checkpoints for verified ledger prefixes and optional checkpoint-aware verification.
- Added filtered, paginated JSONL ledger queries with event-time bounds.
- Added explicit heartbeat-slot coverage reporting with expected-source handling and compressed missing intervals.
- Strengthened verification with canonical JSON and event-ID consistency checks.
- Fixed `:memory:` ledgers so records persist across method connections.
- Added architecture and threat-model documentation; clarified the boundary between heartbeat schedule coverage and generalized evidence-completeness research.
- Expanded tests for checkpoint, query, in-memory, coverage, and CLI behavior.

## 0.1.0 — Initial research prototype

- Added validated security event model and deterministic normalization.
- Added append-only SQLite evidence ledger with SHA-256 hash-chain verification.
- Added JSONL ingestion, verification, and stats CLI.
- Added unit and CLI integration tests.
- Added research documentation and reproducible experiment plan.
- Documented limitations and unimplemented research modules.
