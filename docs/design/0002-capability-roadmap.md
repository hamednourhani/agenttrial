# RFC-0002: Capability Roadmap - Four Pillars & Release Waves

> **Status:** Draft
> **Date:** 2026-12-27
> **Baseline:** `main` @ `66baee6` (schemas `suite/v1`, `scenario/v1`, `provenance/v1`, `treatment/v4`, `run-log/v2`; ADRs 0001-0009)
> **Related:** [roadmap.md](../roadmap.md) · [architecture.md](../architecture.md) · [RFC-0001](0001-testing-strategy.md) · [RFC-0003](0003-agent-context-and-governance.md)

---

## 1. Principle: Design the Seams Globally, Ship in Experiment-Driven Waves

Adding capabilities one experiment at a time creates two avoidable problems:

1. **Schema churn:** repeated `treatment` and `run-log` major bumps, each with its own ADR, upcaster, snapshot update, and docs change.
2. **Ad-hoc engine conditionals:** a cleanup branch, then a map-refresh branch, then a wording branch inside `core/engine.py` hides the longitudinal pipeline and risks breaking fairness invariants across arms.

Instead, the seams are designed once across all planned capabilities, while keeping the [roadmap.md](../roadmap.md) guardrail: **never build speculative adapters ahead of a real experiment**. Capabilities ship in waves that consolidate schema bumps, and each wave is driven by experiments that need it.

---

## 2. Capability Matrix

| Capability | What It Needs from `agenttrial` | Pillar | Wave |
| --- | --- | --- | --- |
| Repeat runs | Nothing (`--run-id run-02` reuses the frozen snapshot and treatment) | - | Now |
| Dependency / architecture map refreshed per task | Optional pre-task hook that generates the map and logs its overhead separately (a static map already works via `--context`) | A | 1 |
| Periodic cleanup step | Scheduled post-task maintenance phase reusing the `smoke -> gate -> feedback` loop, with separate cost and turn accounting | A | 1 |
| Feedback format comparison | Parameterized `FeedbackFormatter` modes (`full`, `names_only`, `summary`) frozen in the treatment | A | 1 |
| Task wording comparison | Per-arm task wording overlay sharing one frozen suite and one hidden gate | A | 1 |
| Other model providers, model comparison | Prompt caching, cache-write pricing, billed-cost reporting | B | 1 |
| Tool ablations (for example no search) | Configurable tool profiles, frozen via `tool_set_version` + `tool_schema_sha256` | B | 1 |
| Session memory across tasks | `SessionMode` beyond `cold_per_task` (for example `warm_compacted`) with deterministic, logged compaction | B | 2 |
| Hidden scenarios after the run | Standalone gate execution against existing or exported code, with no agent calls | C | 2 |
| Longer runs on a new task list | Seed a workspace from a pinned commit without requiring a matching `suite_sha256` | C | 2 |
| Brownfield runs on an existing codebase | Seed workspaces from historical commits of a large existing repository | C | 2 (3 if non-Python) |
| LLM judge, observer only | Isolated judge credentials and separate judge telemetry/cost on a non-gating collector | A | 1-3 |
| LLM judge, gating | `GateResult` telemetry, `scores`, and `error` (`gate_infra_error`), isolated credentials and provenance | D | 3 |
| Other languages (Go, TypeScript, Kotlin) | Adapter-declared suite assets, build-artifact ignores, `shell_command` / `cli_subprocess` / container gates, language metrics, trust flags | D | 3 |

---

## 3. Target Pipeline

The four pillars extend the current pipeline ([architecture.md section 3](../architecture.md#3-fixed-longitudinal-pipeline--bounded-inner-loop)) without breaking existing seams:

```mermaid
flowchart LR
    Init["1. Snapshot / Fork / Seed<br/>(Pillar C)"] --> Pre["2. Pre-Task Hook (opt)<br/>(Pillar A: map / wording)"]
    Pre --> Turn["3. Agent Turn<br/>(Pillar B: session, tools, cache)"]
    Turn --> Smoke["4. Smoke Check<br/>(Pillar D: polyglot adapters)"]
    Smoke -->|"fail & retries left"| Turn
    Smoke -->|"pass / exhausted"| Gate["5. Black-Box Gate<br/>(Pillar D: scores/telemetry/err)"]
    Gate -->|"fail & budget left"| Fb["Feedback Policy<br/>(Pillar A)"]
    Fb --> Turn
    Gate -->|"pass"| Maint["6. Maintenance Phase (opt)<br/>(Pillar A: scheduled cleanup)"]
    Maint -->|"smoke -> gate loop"| Met["7. Metrics / Observer Judge"]
    Gate -->|"stop"| Met
    Met --> Log["8. EventLogger & Report<br/>(feature vs maintenance vs judge cost)"]

    EvalCmd["agenttrial eval (standalone)<br/>(Pillar C)"] --> Gate
```

### Invariants That Stay Preserved
- **Blind delivery:** agents never see future tasks, `scenarios/`, `hooks.py`, or hidden evaluation packs.
- **Treatment-neutral suites (ADR-0003):** cleanup schedules, feedback modes, wording overlays, map hooks, prompt caching, and tool filters live in the treatment, never in `suite.json`.
- **Snapshot-first reproducibility:** every treatment asset (cleanup prompts, wording overlays) is copied and SHA-256 hashed into `treatments/<arm>/` at arm creation and never re-read live on resume.
- **Dependency direction (`import-linter`):** unchanged; zero domain identifiers in `src/agenttrial/`.
- **Forward-schema guard & in-memory upcasters (ADR-0002):** every published run log stays readable without re-runs.
- **No silent degradation (ADR-0006):** unknown pricing reports `n/a`, judge or provider outages surface as `infra_error`, and maintenance cost and failures are always reported next to feature-task totals.

---

## 4. The Four Pillars

### Pillar A - Programmable Task Lifecycle & Turn Policies

1. **Optional pre-task hook (treatment-configured):** runs before iteration 1 of a task.
   - **Generated map:** runs a deterministic local generator (for example an AST dependency map) and supplies the output as a per-task context block or a workspace file (decision 4), logging wall time and bytes separately.
   - **Task wording overlay:** replaces or supplements the task prompt from a snapshotted, arm-specific overlay directory, so all arms still share one frozen suite and one hidden gate.
2. **Scheduled post-task maintenance phase (cleanup):**
   - Frozen in the treatment: schedule (`every_n_tasks` or an explicit list), the snapshotted cleanup prompt and its SHA-256, and optional maintenance-specific limits.
   - Fires after a passing feature task and runs the cleanup turn (`turn_kind="maintenance"`) through the same `smoke -> gate -> feedback` loop, so refactoring cannot silently break black-box behavior.
   - Commits as a distinct maintenance step and reports feature cost, maintenance cost, and total cost side by side.
   - Failure handling: decision 3.
3. **Parameterized `FeedbackFormatter`:** frozen modes behind `TreatmentSpec.feedback_formatter_version`:
   - `full` (today's `core_feedback/v1`: kind, task, scenario, step, expected, actual; max 15 failures, 512 bytes per field),
   - `names_only` (failed task and scenario IDs and the count),
   - `summary` (failure kind and scenario name, without expected/actual payloads).
4. **Observer judge on `Metrics`:** non-gating, runs post-task, never triggers retries; needs isolated judge credentials and separate telemetry/cost.

### Pillar B - Agent Execution Controls

All three sit behind the `Agent` contract.

1. **Prompt caching & billing fidelity:** a frozen prompt-cache setting (for example `cache_control` on Anthropic-compatible chat completions, verified through `--log-http` before full runs), optional cache-write pricing, `cache_write_tokens` telemetry, and optional provider-reported billed cost next to the pricing-table estimate.
2. **Configurable tool profiles:** remove selected tools (for example search) while keeping the remaining file tools identical across arms.
3. **Warm session mode:** keep conversation history across tasks with a deterministic, logged compaction rule. Needs explicit resume and fork semantics. Deferred to Wave 2.

**Where these settings live (open, see decision 8):** prompt caching, tool profiles, and cache-write pricing are settings of one agent adapter. [RFC-0003](0003-agent-context-and-governance.md) proposes an adapter-owned `agent_config` so they do not become core treatment fields. Deciding that first means Wave 1 needs fewer core schema changes.

### Pillar C - Decoupled Evaluation & Workspace Seeding

1. **Standalone `agenttrial eval`:** runs any `Gate` (or an external hidden scenario pack matching `scenario/v1`) against a workspace or an exported `code/<arm>/<run_id>` directory with no agent calls. Outputs a deterministic JSON and Markdown per-scenario breakdown without touching the original experiment's `run-log.jsonl`.
2. **Seeded workspace:** start a new arm's workspace from a pinned git repository and commit (`seed_origin` recorded in treatment/provenance: repository label, commit SHA, optional tree hash, inherited task IDs) without requiring a matching `suite_sha256`. One mechanism covers both longer runs (seed from a finished run into a superset suite) and brownfield runs (seed two bases from two historical commits and run identical new tasks on both).

### Pillar D - Polyglot & Gating-Evaluator Contracts

- **Plugin discovery:** additive `importlib.metadata` entry points (`agenttrial.adapters`) once external adapter packages exist.
- **Adapter-declared suite assets & executable provenance:** replace hardcoded `scenarios/` and `hooks.py` handling in `Snapshotter` and `core/validator.py` with adapter asset manifests; record binary SHA-256, pinned container digests, or judge model and prompt hashes in `provenance/v2`.
- **Lifecycle & build-artifact hygiene:** optional `prepare()` / `cleanup()` hooks for container or service sandboxes; ignore globs (`node_modules/`, `target/`, `dist/`, `.venv/`) in `Workspace.diff_stats()` and `export_clean()`.
- **Gate credentials, telemetry & `gate_infra_error`:** separate credential env var, optional `telemetry` and `error` on `GateResult`, so judge outages surface as infrastructure errors instead of burning retry iterations.
- **Broader `FailureKind` & `scores`:** `process_exit`, `assertion`, `rubric_fail`, `infra_error`, and optional `scores: dict[str, float]` on `GateResult`, with stricter blind-delivery filtering.
- **Gating vs observer split:** a gating judge implements `Gate`; an observer judge implements `Metrics`.
- **Suite trust policy:** capability summary in `validate` / `inspect` plus opt-in flags (`--allow-exec`, `--allow-docker`, `--allow-judge-network`) that refuse by default.

---

## 5. Schema Evolution (Minimizing Churn)

| Wave | Consolidated Bump | What Changes | Compatibility |
| --- | --- | --- | --- |
| **1** | `treatment/v5` + `run-log/v3` | Treatment: maintenance schedule and prompt hash, pre-task hook config, wording overlay manifest, feedback mode, and (unless moved to `agent_config`) prompt cache, cache-write pricing, tool profile. Run log: maintenance phase records (decision 2), `cache_write_tokens` and optional `provider_cost_usd`, pre-task hook timing. | Upcasters `treatment v4 -> v5` and `run-log v2 -> v3` default new fields to `null` / `"full"` / `false`. |
| **2** | `treatment/v6` (+ `provenance/v2` if needed) | `seed_origin`, `session_mode: "warm_compacted"` and compaction config. `agenttrial eval` needs no core schema change. | Upcasters `treatment v5 -> v6`, `provenance v1 -> v2`. |
| **3** | Contract surface + `run-log/v4` (+ `provenance/v3` if an execution environment is added) | `GateResult` telemetry, `scores`, `error`, broader `FailureKind`, adapter asset manifests, ignore globs, capability declarations. | Upcaster `run-log v3 -> v4` with nullable gate fields. |

---

## 6. Waves

| Wave | Scope | ADRs | Schema Bump |
| --- | --- | --- | --- |
| **Now** | No tool changes | None | None |
| **Pre-Wave-1** | [RFC-0001](0001-testing-strategy.md) Layer 1 + Layer 3 + extendability tests; [RFC-0003](0003-agent-context-and-governance.md) fitness checks with today's baseline | None | None |
| **1** | Pillar A core (maintenance phase, feedback modes, pre-task hook, wording overlay) + Pillar B quick wins (prompt cache and pricing, tool profiles) | One consolidated ADR (plus the `agent_config` ADR if decision 8 is accepted) | `treatment/v5` + `run-log/v3` |
| **2** | Pillar C (`eval`, seeding) + warm session mode | 1-2 | `treatment/v6` (+ `provenance/v2`) |
| **3** | Pillar D (polyglot contracts, gate telemetry/scores/errors, new gate and metrics adapters, trust policy) | 1-2 | `run-log/v4` + contract surface |

---

## 7. Open Decisions

Recommendations are marked; nothing here is decided until it becomes an ADR.

1. **Wave 1 scope.** A *(recommended)*: Pillar A core + Pillar B quick wins, `eval` in Wave 2. B: pull `eval` into Wave 1. C: narrow Wave 1 to the maintenance phase + prompt caching, the rest in a follow-up minor release.
2. **Maintenance phase in the run log.** A *(recommended)*: a `phase: "feature" | "maintenance"` field on existing events (defaults to `"feature"` on upcast), so aggregation keeps working by grouping on `phase`. B: dedicated maintenance event types.
3. **Maintenance failure semantics** (cleanup hits `max_iters` without passing the gate). A *(recommended)*: revert to the passing post-task commit, record the failed maintenance attempt with its full cost, and continue. B: stall the arm (exit `6`) like a feature task.
4. **Generated map delivery.** A *(recommended)*: per-task context block from the pre-task hook (keeps the workspace tree and `diff_stats` pure). B: a generated file written into the workspace before each task.
5. **Task wording mechanism.** A *(recommended)*: treatment-side overlay directory snapshotted into `treatments/<arm>/task_overlays/`, so all arms share one suite and one gate. B: one suite per wording.
6. **Workspace seeding CLI.** A *(recommended)*: keep `--fork-from` strict and add a separate `--seed-repo <path>[@<commit>]`. B: relax `--fork-from` with `--allow-suite-change`.
7. **First capability to validate after Wave 1:** maintenance phase, a second model provider with prompt caching, or feedback format.
8. **Adapter-owned settings first** (proposed as [ADR-0011](../adr/0011-adapter-owned-agent-config-and-treatment-v5.md)). Accept the `agent_config` split from [RFC-0003](0003-agent-context-and-governance.md) before Wave 1, so Pillar B settings live with the adapter and only lifecycle settings (Pillar A) change the core treatment schema.
