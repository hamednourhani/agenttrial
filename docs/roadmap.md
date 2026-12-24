# Roadmap

> **Product direction:** Optimize for **Research & Proof** first, designed cleanly to grow into an **Engineering Team A/B CLI Tool**. Explicitly defer hosted platforms, SaaS dashboards, and public leaderboards until real demand earns them.

---

## Core Guardrail: Generalize the Seams, Not the Speculative Features

Every phase follows one discipline: **ship a small, fully understood core paired with real experiments and concrete evidence** — never build speculative multi-language runtimes, dashboards, or plugin frameworks before a real experiment requires them.

```mermaid
flowchart LR
    P1["Phase 1<br/>Pure Core + Contracts<br/>& Python Validation"] --> P2["Phase 2<br/>Real External Agents,<br/>Languages & Skill"]
    P2 --> P3["Phase 3<br/>Pre-Rollout CI Gates<br/>& External Plugins"]
    P3 --> P4["Phase 4 (If Needed)<br/>Multi-Service Sandboxes<br/>& Comparison Viewer"]
```

---

## Phase 1 — Core Runner, Contract Tests & Baseline Re-Validation *(Current Target)*

- Scaffold `agenttrial` (`src/agenttrial/`, `schemas/`, `examples/minimal-v1/`, `docs/`).
- Implement the 4 JSON Schemas (`suite`, `provenance`, `treatment`, `run-log`) + Schema Registry + in-memory upcaster.
- Implement the 5 `Protocol` contracts + explicit in-process `AdapterRegistry` (**Option A**).
- Ship **1 concrete adapter per seam**: `local_git`, `direct_api`, `python_callable`, `python_in_process`, plus `baseline_git` default and `python_ast` optional metrics.
- Implement snapshot-first execution, N arbitrary arms × K runs, mechanically linked `experiment_id` (`exp_<unique_id>`), ordered `--context` snapshots, and zero-local-path sanitization.
- Implement the 7 CLI commands (`validate`, `inspect`, `adapters`, `schemas`, `run`, `status`, `report`) with deterministic `--json` output and exit codes.
- Prove extensibility with shared parametrized contract tests (real + stub adapters) and a 100%-stub engine integration test.
- Migrate `b2b-retail-py` into `agenttrial-suites` and re-run Experiment 1 end-to-end to validate parity before running Experiment 2.

---

## Phase 2 — Real External Agents, New Languages, Bundles & Agent Skill

Triggered only after Phase 1 is validated on real experiments:
- **External agent adapters:** `claude_code` CLI, `codex` CLI, `opencode` CLI, warm-memory / code-graph-enabled agent modes.
- **Cohesive Agent Bundles / Profiles:** Package an `Agent` adapter with its native telemetry parser and optional richer metric collector(s) (e.g., `claude`, `codex` bundles), while preserving the universal core telemetry and per-component overrides.
- **Additional language & gate adapters:** `shell_command` smoke check, `http_blackbox` / `cli_subprocess` gates, `ts_ast` / `go_ast` metrics.
- **Remote git `SuiteResolver`:** Optional `git+https://...@sha#subdir=...` resolver caching fetched suites locally (purely additive behind `SuiteResolver`).
- **Companion Agent Skill:** An opinionated skill using `agenttrial`'s `--json` CLI commands to help engineers *design a suite -> validate -> run an A/B trial -> analyze `run-log.jsonl`*.
- **Single-page user documentation & installable release.**

---

## Phase 3 — Pre-Rollout CI Gates & External Plugin Discovery

- Run `baseline` vs. `candidate` (`AGENTS.md`, skill, or model change) in CI against a pinned suite and fail/warn on regression or cost spikes.
- Additive `importlib.metadata` entry-point discovery (**Option B**) in `AdapterRegistry` if third-party/external adapter packages emerge.

---

## Phase 4 — Multi-Service Sandboxes & Comparison Viewer *(Only If Justified)*

- Containerized `Workspace` adapter + `http_blackbox` `Gate` for testing multi-component / distributed rollout behavior (bringing the runner closer to full production systems).
- Optional lightweight static viewer consuming `run-log.jsonl` for visual cross-arm comparison.

---

## Explicit Non-Goals (For Now)
- Hosted SaaS runner, multi-tenant database, or authentication layer.
- Public benchmark leaderboard / community submission portal.
- Turning `agenttrial` into a general-purpose coding agent or IDE plugin.
- Bundling real domain suites inside the `agenttrial` repository.
