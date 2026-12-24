# Architecture

> **Status:** Normative (pre-implementation baseline)
> **Read this when:** Understanding the pipeline, snapshot-first lifecycle, resume/fork state machine, locking, or repo layout.
> **Source of truth:** This file owns the repo layout tree (§7), experiment directory layout (§5), and orchestration lifecycle (§3, §5). Core principles live in [AGENTS.md](../AGENTS.md).

---

## 1. Product Positioning

**`agenttrial`** is a controlled, reproducible, longitudinal A/B experiment runner for AI coding setups. It executes an ordered sequence of blind requirements (`T01 -> T0N`) against an agent's own accumulating codebase, measuring external black-box pass/fail, extension cost, and regression risk across arbitrary treatment arms.

What `agenttrial` is not:
- Not a general-purpose coding agent or IDE plugin.
- Not a hosted SaaS platform, database, or public leaderboard.
- Not a repository of real benchmark suites (suites live in separate repositories such as `agenttrial-suites`).

---

## 2. The Five Core Architectural Seams

All future extensibility rests on five deliberately small seams:

| Seam | What It Decouples | Canonical Spec |
| --- | --- | --- |
| **1. Versioned Schema & Registry** | Suite/output formats and evolution from the core engine. | [reference/schemas.md](reference/schemas.md) · [ADR-0002](adr/0002-versioned-schemas-and-in-memory-upcaster.md) |
| **2. Pluggable Contracts** | Orchestration loop from concrete `Workspace`, `Agent`, `SmokeCheck`, `Gate`, and `Metrics` adapters. | [reference/contracts.md](reference/contracts.md) · [ADR-0004](adr/0004-pluggable-contracts-and-event-stream-telemetry.md) |
| **3. Local Resolution & Snapshot-First** | Live external suites from active experiments; supports N arms x K runs and resume/fork by ID. | §5 below · [ADR-0003](adr/0003-snapshot-first-experiments-and-treatment-neutral-suites.md) |
| **4. Provenance & Event-Stream Telemetry** | Suite vs runner identity; minimal deterministic reports vs deep analysis; `--context` snapshots; path scrubbing. | [reference/schemas.md](reference/schemas.md) · [ADR-0004](adr/0004-pluggable-contracts-and-event-stream-telemetry.md) |
| **5. CLI, `--json` Surface & Living Docs** | Running from any directory with machine-readable outputs for humans and agent skills. | [reference/cli.md](reference/cli.md) |

---

## 3. Fixed Longitudinal Pipeline & Bounded Inner Loop

The outer orchestration loop is fixed until real experiments justify changing it.

```mermaid
flowchart LR
    S["1. Resolve & Snapshot<br/>(once on create)"] --> W["2. Prepare Workspace<br/>(Workspace)"]
    W --> T["3. Agent Turn<br/>(Agent)"]
    T --> K["4. Auto Smoke Check<br/>(up to auto_smoke_retries)"]
    K -->|"fail & retries left"| T
    K -->|"pass or retries exhausted"| G["5. Black-Box Gate<br/>(Gate)"]
    G -->|"fail & budget left"| T
    G -->|"pass or stop"| M["6. Collect Metrics<br/>(Metrics, optional)"]
    M --> L["7. Log & Export<br/>(EventLogger + code/)"]
    L --> R["8. Report<br/>(CLI + REPORT.md)"]
```

### Bounded Inner Loop (Per Task Attempt)

```text
for iteration in 1..max_iters:
    agent turn (kind="task" on iter 1, kind="gate_feedback" on iter 2+)
    smoke_retries = 0
    smoke_passed_final = false
    for r in 0..auto_smoke_retries:
        smoke_result = smoke.check(workspace)          # fresh subprocess, allow-listed env
        if smoke_result.passed:
            smoke_passed_final = true
            break
        if r == auto_smoke_retries:
            break                                       # fall through to gate anyway
        smoke_retries += 1
        agent turn (kind="smoke_feedback", same iteration, tokens counted)
    gate_result = gate.evaluate(workspace, task_id)     # always runs, fresh subprocess
    collect cheap diff_stats for iteration_finished
    emit iteration_finished
    if gate_result.passed:
        stop_reason = "passed"; break
    if task_tokens >= max_task_tokens:
        stop_reason = "token_cap"; break
    if infra_error:
        stop_reason = "infra_error"; break
    feedback = feedback_formatter.format(gate_result)   # core-owned, max 15 failures
else:
    stop_reason = "max_iters"
```

Key invariants:
- `auto_smoke_retries` defaults to `3` (configurable via `--auto-smoke-retries`). Smoke retries run inside the **same iteration**: they do not consume `max_iters`, and their tokens count toward both iteration and task totals.
- If smoke still fails after all retries, the runner **always proceeds to the gate**. Smoke is advisory; the gate is the sole pass/fail authority.
- The runner drops the agent-visible `smoke_check` tool in Phase 1; `SmokeCheck` runs solely as this post-turn harness stage.

### Stage Notes
- **Resolve & Snapshot:** Validate `suite.json`, `scenario/v1` files, path containment, and `hooks.py` syntax; copy runtime files once into `snapshot/` and write `snapshot/provenance.json`. Skipped on resume/extend/fork.
- **Prepare Workspace:** Create or reset an isolated git repo under `.workspaces/<arm>/<run_id>/`. Never mount `scenarios/`, `hooks.py`, `reference/`, or `tests/`.
- **Collect Metrics:** Always optional and non-gating. `baseline_git` always runs; `python_ast` runs per task when enabled (never per iteration). Cheap `diff_stats` runs per iteration for blast-radius tracking.
- **Log & Export:** Append schema-validated, path-scrubbed events to `run-log.jsonl` and export clean final code (no `.git/`, no bytecode) to `code/<arm>/<run_id>/`.
- **Report:** Print per-arm/per-task summary to stdout (or `--json`) and atomically write `<experiment_id>/REPORT.md`.

---

## 4. Isolation, Blind Delivery & Feedback Channel

1. **Blind delivery:** The agent receives only the current task prompt, optional neutral `standing_brief.md`, and the arm's ordered `--context` blocks. Future tasks, `scenarios/`, `hooks.py`, `reference/`, and `tests/` are never mounted or visible in `.workspaces/`.
2. **Gate feedback channel (explicit, symmetric):** When a gate fails, the runner passes the failure summary back to the agent through the core-owned **`FeedbackFormatter`** (max 15 failures, per-field size cap, path-scrubbed, deterministic order, version recorded in `treatments/<arm>.json`). The agent never sees scenario files on disk.
3. **Subprocess isolation & env scrubbing:** Both `python_callable` (smoke) and `python_subprocess` (gate) execute agent-written code in a **fresh child Python process** with a hard wall-clock timeout (default `30s`) and an **allow-listed environment** (`PATH`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=<workspace>`) - never passing `os.environ` or provider API keys.
4. **Hook loading inside child process:** Optional `hooks.py` is loaded via synthetic module isolation **inside the gate child process**, never inside the runner process.
5. **Path containment:** Every path referenced in `suite.json` resolves strictly inside `suite_root`; symlinks or `../` escaping `suite_root` fail fast before snapshotting.
6. **Path privacy:** See [reference/schemas.md §7](reference/schemas.md#7-path-privacy--pathscrubber-invariant) for the canonical `PathScrubber` and pinned git identity rules.

---

## 5. Snapshot-First Lifecycle, Resume, Fork & Locking

### Experiment Directory Layout

This is the single canonical home for the experiment output layout:

```text
<runs_root>/<experiment_id>/        # Default <runs_root> = ./agenttrial_runs
├── .gitignore                      # Auto-created on create: ignores .workspaces/ and .locks/
├── snapshot/                       # Frozen suite copy (immutable once created)
│   ├── suite.json
│   ├── standing_brief.md           # Present if declared by suite.json
│   ├── tasks/
│   ├── scenarios/
│   ├── hooks.py                    # Present only if declared by suite.json
│   ├── fitness.json                # Present only if declared by suite.json
│   └── provenance.json             # Decoupled suite + runner identity
├── treatments/                     # Frozen treatment identity per arm (arbitrary N arms)
│   ├── unguided.json
│   ├── guided.json
│   └── guided/
│       └── context/                # Ordered copies from repeatable --context (preserves relative subpaths)
├── .locks/                         # Local (.gitignored) per-(arm, run_id) flock files
├── .workspaces/                    # Local (.gitignored) isolated git repos per <arm>/<run_id>
├── code/                           # Clean exported final code (no .git/bytecode)
│   ├── unguided/run-01/
│   └── guided/run-01/
├── run-log.jsonl                   # Append-only schema-validated event stream
└── REPORT.md                       # Generated minimal summary (leaves human README.md untouched)
```

### Snapshot-First & Dirty Trees
- On create, copy runtime suite files once into `snapshot/` and compute the deterministic directory `sha256` in `snapshot/provenance.json`.
- On every resume/extend/fork, re-verify `snapshot/` against `provenance.json` (`sha256`) and exit `5` on mismatch.
- Dirty source suite trees are allowed by default and recorded honestly with `git_dirty: true` (`--require-clean` enforces a clean tree for publication runs).

### Treatment Identity vs Operational Limits
- **Treatment identity** (frozen in `treatments/<arm>.json`, cannot change on resume): `agent`, `model`, `provider`, `base_url_label`, `temperature`, `max_response_tokens`, `session_mode`, `prompt_template_version`, `tool_set_version`, `feedback_formatter_version`, `context` hashes, `pricing` snapshot, and `metrics_collectors`.
- **Operational limits** (`max_iters`, `max_task_tokens`, `auto_smoke_retries`, `step_cap`): logged on every `task_started.limits`. Changing limits on resume is **allowed** and automatically emits `experiment_note(note_kind="limits_changed")`, which `agenttrial report` prints visibly.

### Resume, Attempt & Stop State Machine
1. `agenttrial run` executes selected tasks (`--tasks` range or all remaining) in natural sort order and **stops the arm on the first non-passed task** (exit `6` for model stall `max_iters | token_cap | step_cap`, exit `7` for `infra_error`).
2. Every task-scoped event carries a 1-based `attempt` integer.
3. On resume:
   - Skip any task that already has a passing `task_finished` event.
   - Select the first task without a passing `task_finished`.
   - Reset the workspace to `base_commit` recorded on that task's last `task_started` (discarding broken partial edits).
   - Emit `experiment_note(note_kind="task_resumed")` (plus `limits_changed` if limits changed, and `runner_changed` if `runner_version` / `runner_git_commit` changed).
   - Increment `attempt += 1` with fresh iteration and token counters.
4. **Reporting rule:** A task's pass/fail status is its **latest** `task_finished` event; total tokens and cost **include all failed attempts**.

### Forking an Arm (`--fork-from`, Phase 1)
- `--fork-from <arm>[:<run_id>][@<task_id>]` creates a **new** arm initialized from the git commit of a passed task in an existing arm (defaulting to the source arm's latest passed task).
- Records `forked_from` (`arm`, `run_id`, `task_id`, `commit`) in `treatments/<new_arm>.json` and copies the workspace state into `.workspaces/<new_arm>/<new_run_id>/`.
- Executes strictly from the next task onward using the new arm's own treatment identity and limits.

### Concurrency & Locking
- **Experiment create:** exclusive `mkdir` on `<runs_root>/<experiment_id>`; two concurrent creates of the same ID fail with exit `5`.
- **Per-run lock:** `fcntl.flock` on `.locks/<arm>__<run_id>.lock` prevents running the same `(arm, run_id)` twice simultaneously.
- **Append-only log:** every event is written as a single `write()` of one JSON line under `flock`.
- **Report generation:** `REPORT.md` is written to a temp file and atomically renamed into place.

---

## 6. Repository Layout & Dependency Direction

This is the single canonical home for the `agenttrial` repository layout:

```text
agenttrial/
├── AGENTS.md                   # Always-loaded rules & routing table (CLAUDE.md -> AGENTS.md)
├── README.md                   # Pitch, offline quickstart, navigation table
├── LICENSE                     # MIT
├── pyproject.toml              # uv / [project.scripts] -> agenttrial CLI entrypoint
├── pricing.json                # Versioned optional model pricing table (null if unknown)
├── schemas/                    # Formal versioned JSON Schemas (5 kinds)
│   ├── suite/v1.schema.json
│   ├── scenario/v1.schema.json
│   ├── provenance/v1.schema.json
│   ├── treatment/v1.schema.json
│   └── run-log/v1.schema.json
├── examples/
│   └── minimal-v1/             # Single tiny toy suite (CI fixture + offline quickstart)
├── src/agenttrial/
│   ├── cli.py                  # Thin CLI shell (flags, ID validation, --json, exit codes)
│   ├── core/                   # Engine loop, canonical models, SchemaRegistry, AdapterRegistry,
│   │                           # SuiteResolver, Snapshotter, EventLogger, PathScrubber, FeedbackFormatter
│   ├── contracts/              # 5 Protocol interfaces + frozen Request/Result/Failure dataclasses
│   ├── adapters/               # Phase 1 adapters + stub agent
│   └── report/                 # Deterministic CLI + REPORT.md generator
├── tests/
│   ├── contracts/              # Parametrized contract tests (real + stub adapters)
│   ├── schemas/                # Schema validation, upcaster, doc-example, path-scrub & link tests
│   └── integration/            # 100%-stub engine, snapshot, resume, fork & CLI tests
└── docs/
    ├── GLOSSARY.md
    ├── architecture.md         # This file
    ├── roadmap.md              # Deferred Phase 2+ items only
    ├── phases/phase1-plan.md   # Ordered Phase 1 implementation steps
    ├── reference/              # contracts.md, schemas.md, cli.md
    ├── guides/                 # suite-authoring.md, experiments.md
    ├── adapters/               # One focused spec page per Phase 1 adapter
    └── adr/                    # Append-only Architecture Decision Records
```

### Dependency Direction

```text
cli.py --> core/ --> contracts/ --> (stdlib only)
             |           ^
             |           | implements
             v           |
          report/     adapters/
```

- `core/` resolves adapters strictly via `AdapterRegistry` using `type` discriminators.
- `adapters/` stay independent of one another and never read raw suite dicts.
- `src/agenttrial/` contains zero domain-specific identifiers.
