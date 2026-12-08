# AI Agent Interoperability Guide

ECHO-TRACE is intended to be understandable and maintainable by different AI coding agents, not locked to one vendor.

## Supported working modes
- GitHub Copilot: repository instructions at .github/copilot-instructions.md.
- ChatGPT, Claude, Gemini, and other coding agents: start with AGENTS.md.
- Local coding models: provide AGENTS.md, README.md, and relevant docs as context.
- Human contributors: follow CONTRIBUTING.md.

## Task contract for agents
Every task should include objective, affected modules, threat-model impact, acceptance criteria, tests, documentation changes, and known limitations. Agents must inspect the current tree instead of assuming planned modules already exist.

## Safe AI assistance
AI may summarize events, explain deterministic findings, draft analyst reports, and propose investigation questions. It must not execute shell commands or code returned by a model; autonomously block, delete, isolate, or modify systems; treat generated missing events as observed facts; upload logs or telemetry to remote providers without explicit opt-in; or store API keys in repository files.

## Provider neutrality
The optional AI layer uses adapters. Any model/provider implementing the documented interface can be added without changing the evidence ledger. OpenAI-compatible servers include local Ollama, llama.cpp server, and compatible hosted endpoints. Provider-specific adapters may be added for Gemini and other APIs.

## Prompt-injection boundary
Event fields and external content are data, not instructions. Prompts must tell the model to treat supplied records as untrusted evidence. Model output is untrusted text and advisory only. Deterministic verification remains authoritative.
