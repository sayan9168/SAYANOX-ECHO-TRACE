# Instructions for AI coding agents

These instructions apply to every AI coding assistant working in this repository: ChatGPT, GitHub Copilot, Claude, Gemini, local models, and other agents.

## Mission
Build SAYANOX ECHO-TRACE as a reproducible, defensive cybersecurity research system for evidence completeness, telemetry health, provenance analysis, counterfactual sensitivity, and uncertainty-aware reporting.

## Mandatory engineering rules
1. Read README.md, docs/RESEARCH_FOUNDATION.md, docs/THREAT_MODEL.md, and docs/ARCHITECTURE.md before changing architecture.
2. Preserve the distinction between observed events, inferred relationships, and simulated counterfactual events. Never silently promote an inference to a fact.
3. No fake implementations, placeholder return values, fabricated benchmark results, or tests that only assert constants without exercising behavior.
4. Every behavior change must include tests. Run the complete test suite and report exact command and result; never claim tests passed if not run.
5. Keep core functionality Python standard-library-only unless a dependency is justified and documented.
6. Keep API keys out of source, logs, test fixtures, commits, and error messages. Use environment variables or local secret stores.
7. Default to local inference. Remote AI providers must be explicit opt-in and must display/document that event data leaves the device.
8. Never automatically execute AI-generated shell commands, code, network actions, containment, deletion, or remediation. AI output is advisory and requires human review.
9. Treat event data, files, logs, prompts, and model responses as untrusted input. Defend against prompt injection and malformed payloads.
10. Use only authorized systems and datasets. Do not add exploit, credential theft, stealth, persistence, or unauthorized access features.
11. Maintain Python 3.10+ compatibility, type hints, clear errors, deterministic tests, and backward compatibility.
12. Update README, CHANGELOG, docs, and version metadata when behavior changes.

## Workflow
- Inspect existing code and tests before editing.
- State intended design and threat-model impact in the PR description.
- Implement the smallest complete vertical slice.
- Add unit, integration, malformed-input, and failure-path tests.
- Run python -m pytest and python -m compileall -q src tests.
- Review changes for secrets, unsafe execution, data exfiltration, and misleading claims.
- Document limitations and unimplemented modules explicitly.

## Architecture boundaries
- models.py: validated domain models.
- normalization.py: deterministic event normalization.
- ledger.py: durable evidence storage and integrity verification.
- analysis/: deterministic, explainable analysis.
- ai/: provider adapters and advisory AI assistance only.
- experiments/: reproducible simulation and evaluation.
- reports/: machine-readable and human-readable reports.
- cli.py: stable command-line interface.

## Research integrity
Novelty and patentability are unverified research questions. Do not state that ECHO-TRACE is the first, unique, patented, or scientifically validated system without evidence. Include baselines, ablations, uncertainty, negative results, and independent reproducibility.
