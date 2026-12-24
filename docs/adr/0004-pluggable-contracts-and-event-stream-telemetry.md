# ADR-0004: Pluggable Contracts & Event-Stream Telemetry

- **Status:** Accepted
- **Date:** 2026-12-24

## Context
Adding new coding agents (e.g., Claude Code, Codex), languages, or metric collectors should never require rewriting the core orchestration loop. At the same time, building speculative multi-language runtimes or complex dynamic plugin loaders before Phase 1 validation wastes effort and weakens mental ownership. On the telemetry side, flat 1-row-per-task logs lose per-iteration detail, while ad-hoc unstructured logs break deterministic reporting.

## Decision
1. **Five typed `Protocol` contracts:** `Workspace`, `Agent`, `SmokeCheck`, `Gate`, and `Metrics` communicate strictly via frozen Request/Result dataclasses. Phase 1 ships **one concrete adapter per seam** and proves extensibility with shared parametrized contract tests (real + stub adapters) plus a 100%-stub engine integration test.
2. **Explicit in-process `AdapterRegistry` (Option A):** Map `(contract_kind, type_name) -> factory` explicitly in Phase 1; defer `importlib.metadata` entry-point plugin discovery (Option B) until third-party plugins are needed.
3. **Optional, layered metrics:** `Metrics` is always optional and non-gating. Every `Agent` emits universal core `ExecutionTelemetry` plus optional namespaced `extensions` (e.g., `{"claude": {...}}`). Workspace metrics default to `baseline_git` when unspecified and allow user-selected collectors (e.g., `python_ast`).
4. **Event-stream `run-log.jsonl` (Option B):** Emit typed, schema-validated events (`task_started`, `iteration_finished`, `task_finished`, `experiment_note`). Keep built-in `agenttrial report` minimal and deterministic (filtering `task_finished` only), leaving deep root-cause narrative analysis to humans and AI agents reading the full stream.
5. **Hard path-sanitization constraint:** Never persist workstation absolute paths in provenance, treatments, logs, or generated reports.

## Consequences & Trade-Offs
- **Pros:** Core stays small and fully understandable while remaining cleanly extendable; deterministic reports stay simple while zero per-iteration signal is lost; cross-agent comparisons always share a common core.
- **Cons:** Event-stream logs are larger than 1-line-per-task summaries (still compact JSONL text).

## Revisit When
When integrating external agent CLIs (Phase 2), consider introducing cohesive **Agent Bundles/Profiles** grouping an `Agent` adapter with its native telemetry parser and optional metric collectors while preserving per-component overrides.
