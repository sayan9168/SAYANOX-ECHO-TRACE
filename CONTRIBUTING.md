# Contributing

Thanks for contributing to SAYANOX ECHO-TRACE. This is an early-stage research prototype; reliability, honest limitations, and reproducibility matter more than feature count.

## Before changing code

- Read `AGENTS.md`, `README.md`, and the relevant architecture and threat-model sections.
- Keep observed records, inferred relationships, and simulated hypotheses distinct.
- Describe the objective, affected modules, threat-model impact, acceptance criteria, tests, documentation changes, and known limitations in the pull request.
- Do not claim scientific validation, novelty, patentability, or effectiveness without independent evidence.

## Development and tests

Python 3.10 or newer is required. Runtime dependencies are standard-library-only.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest
python -m compileall -q src tests
```

Add tests for expected behavior, malformed inputs, and relevant failure paths. Keep seeded tests deterministic. Run the complete suite and state the exact command and result in the PR.

## Security and privacy

- Do not add secrets, API keys, telemetry samples containing personal data, or generated datasets to source control.
- Treat events, files, model prompts, and model responses as untrusted input.
- Remote model providers require explicit opt-in and clear disclosure that event data leaves the device. Never execute model output or connect it to automatic containment or destructive actions.
- Do not add exploit, credential theft, stealth, persistence, or unauthorized access functionality.
- Preserve the local-only and standard-library defaults unless a dependency or network feature is justified, documented, and reviewed.

## Research data and reporting

Only use datasets that are owned or explicitly authorized for analysis. Do not commit third-party datasets unless redistribution is allowed by their license. Before an experiment, record its source, version, canonical URL, license, retrieval date, SHA-256, preprocessing, and citation in the dataset manifest. Report assumptions, baselines, ablations, uncertainty, negative results, and simulator limitations; never fabricate results.

## Documentation and release metadata

Update `README.md`, the relevant material in `docs/`, `CHANGELOG.md`, and version metadata (`pyproject.toml`, `src/echotrace/__init__.py`, and `CITATION.cff`) when behavior or release version changes. Keep claims aligned with what tests and independent evaluation actually establish.
