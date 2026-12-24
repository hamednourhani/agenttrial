# ADR-0004: Pluggable Contracts & Event-Stream Telemetry

- **Status:** Accepted
- **Date:** 2026-12-24

## Context
Adding new coding agents, languages, or metric collectors should never require rewriting the core orchestration loop. At the same time, running untrusted agent-generated code inside the runner process breaks timeouts, `sys.modules` isolation, and API-key secrecy. On the telemetry side, flat 1-row-per-task logs lose per-iteration detail (needed for MTTR and blast radius), while ad-hoc unstructured logs break deterministic reporting.

## Decision
1. **Five typed `Protocol` contracts:** `Workspace`, `Agent`, `SmokeCheck`, `Gate`, and `Metrics` communicate strictly via frozen Request/Result/Failure dataclasses. Phase 1 ships the concrete adapters listed in [../reference/contracts.md](../reference/contracts.md) and proves extensibility with shared parametrized contract tests (real + stub adapters) plus a 100%-stub engine integration test.
2. **Subprocess isolation for smoke and gate:** Both `python_callable` and `python_subprocess` execute agent-written code in a fresh child Python subprocess with a hard timeout and an allow-listed environment (never provider API keys). Optional `hooks.py` runs inside the gate child process.
3. **Explicit in-process `AdapterRegistry`:** Map `(contract_kind, type_name)` to `(factory, config_type, config_schema)` explicitly in Phase 1; defer `importlib.metadata` entry-point plugin discovery until third-party plugins are needed.
4. **Optional, layered metrics:** `Metrics` is always optional and non-gating. Every `Agent` emits universal normalized `ExecutionTelemetry` (`input_tokens` including `cached_tokens`, `reasoning_tokens`, `served_model`, `cost_usd` or `None`) plus optional namespaced `extensions`. Workspace metrics always include `baseline_git` and support `python_ast` in Phase 1.
5. **Event-stream `run-log.jsonl`:** Emit typed, schema-validated events (`task_started`, `iteration_finished`, `task_finished`, `experiment_note`). `agenttrial report` prints a concise per-arm/per-task summary (no averaging, no pre-judged labels) and atomically writes `REPORT.md`, leaving any human `README.md` untouched.
6. **Hard path-sanitization constraint:** `PathScrubber` inside `EventLogger` and `FeedbackFormatter` scrubs workstation paths, `$HOME`, and temp roots from every string (including tracebacks) before persisting.

## Consequences & Trade-Offs
- **Pros:** Core stays small, safe, and extendable; deterministic reports stay honest while preserving full MTTR and blast-radius data; cross-agent comparisons share one normalized core.
- **Cons:** Event-stream logs are larger than 1-line-per-task summaries (still compact JSONL text).

## Revisit When
When integrating external CLI coding agents (Phase 2), evaluate cohesive Agent Bundles/Profiles grouping an `Agent` adapter with its native telemetry parser and optional metric collectors while preserving per-component overrides.

## Amendments
- **2026-12-24 (review 4 I5):** Formally recorded `guide {using,suites,analysis}` as the 8th Phase 1 CLI command so packaged users installed without cloning the repository can print the bundled user/agent playbooks directly.
