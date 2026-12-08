# Literature Review and Prior-Art Matrix

**Status:** Initial reading map, not an exhaustive systematic review. Verify bibliographic details against canonical publisher records before publication.

## 1. Provenance-based intrusion detection
*Provenance-based Intrusion Detection Systems: A Survey*, ACM Computing Surveys (2022), DOI: 10.1145/3539605, surveys provenance-based intrusion detection using relationships among processes, files, users, sockets, and system operations.

**Implication:** provenance graphs and graph-based IDS are established. Merely adding a graph representation is not a novelty claim.

## 2. Whole-system provenance and investigation
KAIROS, IEEE Symposium on Security and Privacy (2024), is a relevant system for practical intrusion detection and investigation using whole-system provenance.

**Implication:** compare with provenance-based detection and attack reconstruction, not only simple flow-based IDS baselines.

## 3. Causal attack reconstruction
GRAIN explores graph neural networks and reinforcement learning for causality discovery and multi-step attack reconstruction.

**Implication:** causal graph construction and attack-path reconstruction alone are insufficient novelty claims.

## 4. Provenance graph similarity
Recent work on causality-preserving metrics for attack structure demonstrates that graph similarity and structural preservation have also been studied.

**Implication:** any new reconstruction metric must be compared with established graph and causal similarity measures.

## 5. Practical evaluation
Recent evaluation work, including *Sometimes Simpler is Better* (USENIX Security 2025), highlights operational constraints and the need to compare complex systems with simpler alternatives.

**Implication:** report CPU, memory, throughput, latency, storage, and operational assumptions alongside detection metrics.

## 6. Incomplete telemetry
Research has begun examining intrusion detection under missing telemetry, including lightweight observability-conditioned approaches in IoT settings.

**Implication:** robustness to missing features or telemetry is not automatically novel. Narrow the contribution to a testable combination, such as workload-conditioned evidence deficit plus counterfactual impact on reconstruction and calibrated uncertainty.

## Comparison matrix

| Research area | Established capability | ECHO-TRACE question |
|---|---|---|
| Provenance IDS | Event relationships and attack graph analysis | What does evidence quality add beyond graph detection? |
| Causal reconstruction | Multi-step causal path reasoning | How does missing evidence alter path confidence? |
| Sensor health | Heartbeats and availability metrics | Can health signals be connected to downstream causal impact? |
| Missing-data robust ML | Masking, imputation, robust learning | Can counterfactual sensitivity improve analyst-facing uncertainty? |
| Calibration | Probability calibration and uncertainty metrics | Does evidence completeness improve calibration under telemetry loss? |

## Required reading verification
1. Verify title, authors, venue, year, DOI, and publication status from publisher/proceedings.
2. Read full papers, not only abstracts.
3. Record exact sections and claims relevant to each contribution.
4. Add newer work from 2025–2026.
5. Search cited-by and reference lists.
6. Record explicit similarities and differences.

## Search queries
- "missing telemetry" intrusion detection
- "incomplete observability" cybersecurity
- "event loss" provenance intrusion detection
- "sensor health" attack reconstruction
- counterfactual security event logs
- uncertainty calibration provenance intrusion detection
- telemetry degradation causal attack graph
- evidence completeness security monitoring

Do not describe this document as exhaustive until databases, search dates, inclusion/exclusion criteria, and screening results are recorded.
