# SAYANOX ECHO-TRACE

**Evidence-Completeness-Aware Threat Reasoning**

An experimental, software-only cybersecurity research system for normalized event ingestion, tamper-evident evidence storage, telemetry completeness analysis, provenance-oriented reasoning, and uncertainty-aware investigation.

> **Research status:** Early prototype. This initial release implements Phase 1: normalized event ingestion and an append-only, hash-chained SQLite evidence ledger. The Evidence Deficit Estimator (EDE), Counterfactual Evidence Engine (CER), and Uncertainty-Aware Attack Reasoner (UAAR) are proposed research modules and are not implemented yet.

## Research problem

Security monitoring systems reason from partial observations. Events can be absent because of sensor downtime, dropped messages, filtering, queue overflow, clock errors, workload changes, or deliberate interference. An absent event is not proof that the event did not occur.

ECHO-TRACE investigates how evidence quality and uncertainty can be represented explicitly, and how missing telemetry may affect downstream threat assessments.

## Implemented in v0.1.0

- Strict normalization of JSON security events.
- UTC timestamp handling and deterministic canonical serialization.
- SQLite-backed append-only evidence ledger.
- SHA-256 event digests and a hash chain across ledger records.
- Idempotent ingestion of identical events.
- Detection of conflicting reuse of an event identifier.
- Ledger integrity verification.
- JSON Lines CLI for ingestion and verification.
- Unit tests and a reproducible local development setup.

## Not implemented

- Production endpoint monitoring or kernel-level sensors.
- A validated intrusion-detection model.
- Recovery of genuinely missing events.
- Automatic containment or blocking.
- Demonstrated novelty, patentability, or superiority over existing systems.

Counterfactual events, when implemented, will be explicitly labelled as simulated hypotheses and never represented as observed facts.

## Quick start

Requires Python 3.10 or newer.

    python -m venv .venv
    source .venv/bin/activate
    python -m pip install -e ".[dev]"
    pytest

Create an events.jsonl file containing one JSON object per line:

    {"timestamp":"2026-01-01T10:00:00Z","source":"host-1","subject":"proc:42","object":"file:/tmp/demo","event_type":"file.write","attributes":{"bytes":12}}
    {"timestamp":"2026-01-01T10:00:01Z","source":"host-1","subject":"proc:42","object":"net:example.test:443","event_type":"network.connect","attributes":{"protocol":"tcp"}}

Ingest and verify:

    echotrace ingest --db ./echotrace.db --input ./events.jsonl
    echotrace verify --db ./echotrace.db

Without installing the console script:

    PYTHONPATH=src python -m echotrace.cli verify --db ./echotrace.db

## Event schema

| Field | Required | Meaning |
|---|---:|---|
| timestamp | yes | ISO-8601 timestamp with timezone |
| source | yes | Sensor or event-source identifier |
| subject | yes | Initiating entity, such as a process |
| object | yes | Target entity, such as a file or network endpoint |
| event_type | yes | Event category |
| attributes | no | Event-specific JSON object |
| event_id | no | Stable caller-supplied ID; otherwise deterministically generated |

Timestamps without a timezone are rejected to avoid ambiguous ordering.

## Integrity model and limitations

Each record stores a SHA-256 digest of its canonical event JSON and a chain digest that commits to the previous ledger record. This makes many forms of accidental or unauthorized modification detectable during verification.

A hash chain does **not** prove that all events were collected, that a sensor was trustworthy, or that an attacker could not rewrite the entire database and recompute the chain. Stronger guarantees require externally anchored checkpoints, protected keys, trusted collection, and independent monitoring.

## Research plan

1. Phase 0 — Research foundation: literature review, patent landscape, hypotheses, protocol, and threat model.
2. Phase 1 — Evidence ledger: implemented in this initial release.
3. Phase 2 — Evidence Deficit Estimator: planned.
4. Phase 3 — Provenance graph: planned.
5. Phase 4 — Counterfactual evidence analysis: planned.
6. Phase 5 — Uncertainty calibration and reporting: planned.
7. Phase 6 — Benchmarking and ablation studies: planned.

See docs/ for research materials and CHANGELOG.md for implementation history.

## Responsible research

Use only systems and datasets you own or are explicitly authorized to analyze. This project is designed for defensive monitoring, offline experiments, and reproducible research.

## License

Apache License 2.0. See LICENSE.

## Citation

A formal research paper has not yet been published. Do not cite this prototype as a peer-reviewed result. Citation metadata is provided for software identification.
