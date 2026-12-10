# Research Foundation

## Working title
**Evidence-Completeness-Aware Cyber Threat Reasoning under Degraded Security Telemetry**

Project: SAYANOX ECHO-TRACE.

## Status and claim discipline
This is a proposed research direction, not a validated invention. No novelty, patentability, detection superiority, or real-world effectiveness claim is made. The current implementation includes an event ledger, local integrity checks, portable unsigned checkpoints, filtered queries, re-ingestable JSONL export, heartbeat-slot coverage, a median-rate comparison over operator-selected baselines with descriptive bootstrap resampling summaries, an observed-edge provenance graph, seeded synthetic event-drop sensitivity analysis with a multi-rate sweep, and metrics for externally supplied binary probabilities and labels. These utilities are research scaffolding: the rate comparison is not a calibrated EDE, bootstrap summaries are not confidence or prediction intervals, the calibration command does not fit or calibrate a predictor, graph connectivity is not causal reasoning, simulation quantiles are not confidence intervals, and synthetic dropout does not recover missing events.

## Problem
Host and network security analytics operate on partial observations. Events can be absent because of sensor downtime, dropped messages, filtering, queue overflow, clock errors, workload changes, or adversarial interference. A downstream detector may interpret missing evidence as benign absence, or overreact to ordinary changes in event volume.

## Research question
Can evidence-completeness modelling combined with counterfactual sensitivity analysis improve the reliability and calibration of attack-path reasoning when telemetry is degraded, compared with detection and sensor-health baselines?

## Candidate contributions to test
1. A source- and event-category-conditioned estimator of evidence deficit that accounts for workload variation and independent sensor-health signals.
2. A counterfactual sensitivity metric measuring how plausible missing-event scenarios could change an attack assessment.
3. A threat output separating threat likelihood, evidence completeness, and reconstruction uncertainty.
4. A reproducible benchmark protocol with controlled missingness, sensor outages, benign workload shifts, and ablation experiments.

These are candidate contributions. Prior art may already cover some or all of them. Retain a contribution only if literature review, claim analysis, and experiments support a defensible distinction.

## Scope
In scope: offline event-stream analysis, defensive telemetry quality assessment, provenance-oriented event relationships, synthetic missingness injection, counterfactual scenario simulation, calibration-metric evaluation of user-supplied probabilities and labels, reproducibility, CPU-only software.
Out of scope: exploitation, stealth, persistence, unauthorized access, automatic destructive response, claims that missing events have been recovered as facts, and production endpoint-agent deployment in the initial prototype.

## Threat model
Potential failures include accidental loss, duplication, delay, reordering, sensor process failure, filtering, configuration drift, workload changes, compromised event sources, and deliberate selective suppression.

The prototype assumes the host running the ledger and its database are not fully compromised. A local hash chain cannot defend against an actor able to rewrite the entire database and recompute all hashes. Portable unsigned checkpoints are implemented, but they only help when protected independently from the database; protected signing keys and managed external anchoring remain future work.

## Scientific safeguards
- Separate training, validation, and test data by time, host, or scenario.
- Do not tune thresholds on the final test set.
- Report confidence intervals and repeated-run variability.
- Include benign workload shifts.
- Preserve raw input provenance and transformation configuration.
- Mark simulated counterfactual events as simulated.
- Publish negative and inconclusive results.
- Respect dataset licenses and attribution.

The current rate-deficit bootstrap resamples selected baseline-window rates and reports empirical percentiles only. These summaries are not confidence/prediction intervals and do not satisfy the inferential uncertainty requirement above. The calibration-metrics CLI evaluates a caller-supplied labeled prediction sample; it neither produces threat probabilities nor fits/calibrates a model. ECE/MCE are bin- and sample-dependent, and no independent dataset or validation study is bundled.

## Decision gate
Proceed beyond prototype status only if claim-level prior-art review identifies a defensible gap; the proposed metric is mathematically well-defined; the model beats relevant baselines on pre-registered metrics without unacceptable false-positive or resource costs; and results reproduce on independent seeds and external data.
