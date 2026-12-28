# Roadmap

This page shows what `agenttrial` includes in Phase 1 and what is deferred to later phases. Read it to check whether a capability belongs in the current release or a later one. It is for contributors and users deciding what to expect.

The product direction is to optimize for reproducible experiments and clean extensibility first, and to defer hosted platforms, SaaS dashboards, and public leaderboards. This page is informative, not normative.

---

## Core Guardrail: Generalize the Seams, Not Speculative Features

In practice this means: ship a small, fully understood core paired with real experiments and concrete evidence. Build Phase 2+ adapters only when a real experiment requires them.

```mermaid
flowchart LR
    P1["Phase 1<br/>Pure Core, Contracts<br/>& Python Suite Validation"] --> P2["Phase 2<br/>External CLI Agents,<br/>Languages & Skill"]
    P2 --> P3["Phase 3<br/>Pre-Rollout CI Gates<br/>& External Plugins"]
    P3 --> P4["Phase 4 (If Needed)<br/>Multi-Service Sandboxes<br/>& Comparison Viewer"]
```

---

## Phase 1 - Core Runner, Contract Tests & Full Metrics *(Current Target)*

Phase 1 includes:
- Pure core engine, 5 JSON Schemas (`suite`, `scenario`, `provenance`, `treatment`, `run-log`), SchemaRegistry + in-memory upcaster.
- 5 `Protocol` contracts + explicit in-process `AdapterRegistry`.
- 6 concrete adapters (`local_git`, `direct_api`, `python_callable`, `python_subprocess`, `baseline_git`, `python_ast`) + built-in `stub` agent.
- Snapshot-first execution, N arms x K runs, resume with changed limits, `--fork-from`, `--tasks`, repeatable `--context`, `PathScrubber`, `flock` locking.
- 8 CLI commands (`validate`, `inspect`, `adapters`, `schemas`, `guide`, `run`, `status`, `report`) with deterministic `--json`, exit codes `0-7`, terminal report summary, and atomic `REPORT.md`.
- Two vendor-agnostic skills: `suite-design` (`.claude/skills/suite-design/`) to design an experiment and write and validate a Suite Pack, and `run-experiment` (`.claude/skills/run-experiment/`) to run, monitor, resume, report, and analyse it.
- User guides and PyPI installable release (`pip install agenttrial`, `pipx`, `uv tool`).

---

## Phase 2 - External Agents, New Languages, Bundles & Agent Skill *(Deferred)*

Do not build any of the following during Phase 1:
- **External CLI agent adapters:** `claude_code` CLI, `codex` CLI, `opencode` CLI (accepting `--model` via CLI and native agent tools/telemetry).
- **Cohesive Agent Bundles / Profiles:** Group an `Agent` adapter with its native telemetry parser and optional richer metric collector(s) (e.g., `claude`, `codex` bundles) while keeping universal core telemetry and per-component overrides.
- **Additional language & gate adapters:** `http_blackbox` gates for servers and GUIs, `ts_ast` / `go_ast` metrics. (The language-neutral `command` smoke check and gate for programs that read and write JSON lines already shipped, see [ADR-0012](adr/0012-language-neutral-command-adapters.md).)
- **Remote git `SuiteResolver`:** Optional `git+https://...@sha#subdir=...` resolver caching fetched suites locally.
- **Vendor-specific skill packaging and richer skills:** The vendor-agnostic `suite-design` and `run-experiment` playbooks ship in Phase 1. Phase 2 may add vendor wrappers and an installer command if real usage shows demand.

---

## Phase 3 - Pre-Rollout CI Gates & External Plugin Discovery *(Deferred)*

- Run `baseline` vs `candidate` (`AGENTS.md`, skill, or model change) in CI against a pinned suite and fail/warn on regressions or cost spikes.
- Additive `importlib.metadata` entry-point discovery in `AdapterRegistry` if third-party adapter packages emerge.

---

## Phase 4 - Multi-Service Sandboxes & Comparison Viewer *(Deferred, Only If Justified)*

- Containerized (Docker) `Workspace` adapter + `http_blackbox` `Gate` for multi-service rollout experiments.
- Optional lightweight static viewer consuming `run-log.jsonl`.

---

## Explicit Non-Goals

These are things `agenttrial` does not aim to become:
- Hosted SaaS runner, multi-tenant database, or authentication layer.
- Public benchmark leaderboard / community submission portal.
- General-purpose coding agent or IDE plugin.
- Bundling real domain suites inside `agenttrial`.
