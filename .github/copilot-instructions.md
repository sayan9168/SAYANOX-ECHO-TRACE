# GitHub Copilot instructions

Follow repository-wide instructions in /AGENTS.md. Read the research foundation and threat model before implementing features. Keep evidence provenance explicit: observed, inferred, and simulated data must never be conflated. Add meaningful tests for every behavior change. Do not add placeholder implementations, hard-coded credentials, automatic execution of AI-generated commands, or unverified research claims. Prefer Python standard library and local-first operation. Run python -m pytest and python -m compileall -q src tests before reporting completion.
