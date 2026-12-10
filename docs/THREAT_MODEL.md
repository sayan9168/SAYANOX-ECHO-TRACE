# ECHO-TRACE Threat Model

## Scope and security objective

This model covers the local research prototype: normalized JSONL ingestion, SQLite ledger storage, hash-chain verification, portable checkpoints, record queries, heartbeat coverage, baseline-relative rate comparison with descriptive bootstrap summaries, observed-event provenance graphs, seeded synthetic-missingness experiments, and evaluation of caller-supplied probability/label CSVs. The objective is to preserve event provenance and make some classes of ledger modification detectable while avoiding unsupported conclusions from absent telemetry or overstatement of statistical evaluation outputs.

It does not model a production sensor deployment or claim that the host, operating system, event sources, or operator are trustworthy.

## Assets

- Canonical event records and their stable identifiers.
- Ledger sequence, event digests, chain digests, and ingestion timestamps.
- Independently retained checkpoint files and local JSONL exports.
- Correct interpretation of analysis outputs and separation of observed data from assumptions.

## Threats and failure modes considered

- Malformed or ambiguous timestamps and malformed JSON event values.
- Duplicate event IDs with conflicting content.
- Accidental or unauthorized edits to a ledger record, broken ordering, or internal chain inconsistency.
- Accidental use of an unsupported or malformed checkpoint.
- Telemetry inactivity, delayed or missing heartbeat events, and an expected source that has no records during the analysis window.
- Misinterpretation of low event volume against a selected historical baseline as proof that specific records are missing.
- Misinterpretation of graph connectivity as causal/attack evidence, or of synthetic dropout results as real observed loss.
- Malformed probability/label CSV input, or overinterpretation of binned calibration metrics and baseline resampling percentiles as validated performance or inferential intervals.

## Controls in this prototype

- Event normalization validates required fields, timezone-aware timestamps, event types, and JSON-compatible attributes.
- Deterministic canonical serialization supports stable event hashes.
- A unique event ID constraint, append-only SQLite triggers, and a SHA-256 chain detect common duplicate and modification cases.
- Verification checks sequence continuity, canonical payloads, event ID consistency, event digests, and chain links.
- Checkpoint parsing validates schema and digest shape. Checkpoint verification checks an anchored prefix as well as the full current chain.
- Heartbeat analysis requires the operator to provide expected source(s), schedule interval, event type, and half-open time window. Sources with zero matching records remain visible in the output.
- Coverage output states its limited interpretation. The tool does not generate replacement events or perform automated response.
- Baseline-rate output includes the selected source/category, per-window rates, observed count, and an explicit not-estimable state for zero median baseline rates. Seeded bootstrap resampling is bounded, records its seed, and labels percentiles as descriptive sensitivity summaries—not confidence or prediction intervals.
- Calibration CSV parsing requires unique headers and the probability/label columns, rejects malformed row widths and invalid values, and reports metric definitions and limitations. The evaluator does not fit or transform a predictor; one-class samples trigger a warning.
- Provenance edges retain supporting event IDs; derived paths are labelled inferred connectivity. Synthetic missingness reports disclose the Bernoulli dropout assumption, seed, and simulated outcome class.
- Ledger-backed analysis commands verify the ledger before processing records. The standalone calibration evaluator does not open a ledger and is explicitly limited to caller-supplied CSV values.
- Event export is written through a temporary file, avoids overwriting by default, supports explicit replacement, and reports a SHA-256 digest of its exact bytes.
- Dropout sweeps are seeded and bounded by run/rate limits; outputs identify themselves as simulations and describe empirical percentiles without calling them confidence intervals.

## Assumptions

- The user is authorized to collect and analyze the input data.
- The database and application are not being manipulated by an attacker with unrestricted host or database access during use.
- For heartbeat reports, the supplied event type is a meaningful heartbeat and the supplied interval and expected source list are appropriate for the experiment.
- Checkpoints used as external anchors are protected independently from the database.
- User-supplied probabilities and labels are meaningful for the intended evaluation and labels are correct; the tool does not verify their provenance or sampling design.

These are explicit assumptions, not controls proven by the software.

## Out of scope and residual risks

- A privileged attacker can remove or replace triggers, rewrite the whole database, and recompute its hashes. Without an independently protected checkpoint or signing key, the local chain cannot prove its original history.
- Checkpoints are unsigned. They do not authenticate who created them, protect confidentiality, or prevent rollback if an attacker can also replace the retained anchor.
- The ledger cannot establish sensor identity, trustworthy clocks, complete collection, or whether events were suppressed before ingestion.
- Hash chaining does not prevent deletion of the entire database or denial of service.
- Heartbeat schedule coverage does not establish why a slot is empty, the health of a sensor between heartbeats, or completeness of security events.
- Baseline-rate deviations can be caused by benign workload changes, seasonality, configuration changes, or unrepresentative baseline selection. The estimate is not statistically calibrated and does not identify lost records.
- Baseline bootstrap percentiles describe sensitivity to resampling the selected windows equally, regardless of duration. They do not model count-level sampling noise, time dependence, workload covariates, baseline selection, or unobserved variation and must not be interpreted as confidence or prediction intervals.
- Calibration metrics are only as meaningful as the supplied predictions, labels, sampling design, and bin choice. ECE/MCE can change with binning and sample composition; no generalization, predictor calibration, or detection quality is established.
- Provenance paths are graph connectivity only. They are not temporally constrained and do not establish causality, intent, or an attack path.
- Synthetic event dropout explores sensitivity under the chosen independent random deletion model. It is not a model of any real adversary or of actual loss mechanisms. Sweep percentiles are not confidence intervals.
- Export checksums identify bytes but do not authenticate exports. An attacker able to replace both an export and its recorded checksum can rewrite them together.
- Event records may contain sensitive information. This prototype does not implement encryption at rest, role-based access control, retention management, or redaction.
- Query and verification resource use can grow with ledger size; large-scale performance hardening is future work.

## Operational guidance

- Keep raw input and ledger backups under appropriate access controls.
- Retain checkpoint copies in a separately controlled location if external tamper evidence is needed.
- Review event collection and source identity independently.
- Treat heartbeat results as a data-quality signal for investigation, not as a finding of compromise or proof of missing attack activity.
- Do not connect automated blocking or destructive actions to prototype outputs.
