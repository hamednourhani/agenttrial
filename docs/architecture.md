# Architecture

This page explains how an `agenttrial` run works: the pipeline each task goes through, how an experiment is created and frozen, how resume and fork behave, how locking works, what the threat model covers, and how the repository is laid out. It is written for curious users and new contributors, and it can be read top to bottom. For definitions of terms such as arm, run, iteration and attempt, see [GLOSSARY.md](GLOSSARY.md).

> **Note:** This page is normative and is the source of truth for the repo layout tree (section 6), the experiment directory layout (section 5), and the orchestration lifecycle (sections 3 and 5). Core principles live in [AGENTS.md](../AGENTS.md).

## Contents

1. [Product Positioning](#1-product-positioning) - what the tool is and is not
2. [The Five Core Architectural Seams](#2-the-five-core-architectural-seams) - the main extension points
3. [Fixed Longitudinal Pipeline & Bounded Inner Loop](#3-fixed-longitudinal-pipeline--bounded-inner-loop) - what happens for each task
4. [Isolation, Blind Delivery, Feedback Channel & Threat Model](#4-isolation-blind-delivery-feedback-channel--threat-model) - what the agent can and cannot see
5. [Snapshot-First Lifecycle, Resume, Fork & Locking](#5-snapshot-first-lifecycle-resume-fork--locking) - experiment layout, resume, fork, locks
6. [Repository Layout & Dependency Direction](#6-repository-layout--dependency-direction) - where code lives

---

## 1. Product Positioning

**`agenttrial`** is a controlled, reproducible, longitudinal A/B experiment runner for AI coding setups. It executes an ordered sequence of blind requirements (`T01 -> T0N`) against an agent's own accumulating codebase, measuring external black-box pass/fail, extension cost, and regression risk across arbitrary treatment arms.

In short, it runs a fixed list of tasks against an agent and checks the results from the outside. What `agenttrial` is not:
- Not a general-purpose coding agent or IDE plugin.
- Not a hosted SaaS platform, database, or public leaderboard.
- Not a repository of real benchmark suites (suites live in separate repositories such as `agenttrial-suites`).

---

## 2. The Five Core Architectural Seams

A "seam" is a boundary where one part of the system can change without touching the others. The table below lists the five seams, what each one separates, and where its full specification lives.

| Seam | What It Decouples | Canonical Spec |
| --- | --- | --- |
| **1. Versioned Schema & Registry** | Suite/output formats and evolution from the core engine. | [reference/schemas.md](reference/schemas.md) · [ADR-0002](adr/0002-versioned-schemas-and-in-memory-upcaster.md) |
| **2. Pluggable Contracts** | Orchestration loop from concrete `Workspace`, `Agent`, `SmokeCheck`, `Gate`, and `Metrics` adapters. | [reference/contracts.md](reference/contracts.md) · [ADR-0004](adr/0004-pluggable-contracts-and-event-stream-telemetry.md) |
| **3. Local Resolution & Snapshot-First** | Live external suites from active experiments; supports N arms x K runs and resume/fork by ID. | §5 below · [ADR-0003](adr/0003-snapshot-first-experiments-and-treatment-neutral-suites.md) |
| **4. Provenance & Event-Stream Telemetry** | Suite vs runner identity; minimal deterministic reports vs deep analysis; `--context` snapshots; path scrubbing. | [reference/schemas.md](reference/schemas.md) · [ADR-0004](adr/0004-pluggable-contracts-and-event-stream-telemetry.md) |
| **5. CLI, `--json` & Observability** | Running from any directory with machine-readable outputs and live operator visibility. | [reference/cli.md](reference/cli.md) · [reference/observability.md](reference/observability.md) |

---

## 3. Fixed Longitudinal Pipeline & Bounded Inner Loop

Every task goes through the same stages, shown left to right in the diagram below. Look for the loops: the agent turn repeats after a failed smoke check or a failed gate, and an `infra_error` skips straight to logging.

```mermaid
flowchart LR
    S["1. Resolve & Snapshot<br/>(once on create)"] --> W["2. Prepare Workspace<br/>(Workspace)"]
    W --> T["3. Agent Turn<br/>(Agent)"]
    T -->|"infra_error"| L
    T -->|"completed / cap"| K["4. Auto Smoke Check<br/>(0 or up to auto_smoke_retries)"]
    K -->|"fail & retries left"| T
    K -->|"pass or retries exhausted"| G["5. Black-Box Gate<br/>(Gate)"]
    G -->|"fail & budget left"| T
    G -->|"pass or stop"| M["6. Collect Metrics<br/>(Metrics, optional)"]
    M --> L["7. Log & Export<br/>(EventLogger + code/)"]
    L --> R["8. Report<br/>(CLI + REPORT.md)"]
```

### Turn-Result State Table (Per Iteration `1..max_iters`)

The table below says what happens after each possible outcome of an agent turn. Each iteration starts with an agent turn (`kind="task"` on iteration 1, `kind="gate_feedback"` on iteration 2+). `step_cap` counts **one model response plus its tool calls**.

| Agent Turn Outcome | Smoke Check Stage | Gate Stage | Next Action |
| --- | --- | --- | --- |
| `infra_error` | Skipped | Skipped | Emit partial `iteration_finished` (`gate_passed: null`, `failure_class: null`); stop task with `stop_reason = "infra_error"` |
| `step_cap`, `token_cap`, or `context_overflow` | Runs if `auto_smoke_retries > 0` (no retries) | Always runs on partial work | If gate passes -> `passed`; else stop task with agent's `stop_reason` |
| `completed` | Skipped if `auto_smoke_retries == 0`; else checks up to `auto_smoke_retries` fix turns in same iteration | Always runs (even if smoke still fails) | If gate passes -> `passed`; else if `task_tokens >= max_task_tokens` -> `token_cap`; else format feedback and continue |
| Loop exhausts `max_iters` | - | - | Stop task with `stop_reason = "max_iters"` |

Each row, and the invariants below about smoke retries, iterations and token budgets, is pinned by `tests/acceptance/test_turn_result_state_matrix.py`, which runs the real engine against fakes and asserts only on the run log and the requests the agent receives.

Key invariants (rules that always hold):
- `auto_smoke_retries` defaults to `3`. Setting `0` skips the smoke check stage entirely.
- Smoke retries run inside the **same iteration** (do not consume `max_iters`); their tokens count toward both iteration and task totals.
- `SmokeCheck` runs solely as this post-turn harness stage (no agent-visible `smoke_check` tool in Phase 1).
- **Crashed-attempt accounting:** `report` sums token and cost totals across **`iteration_finished` events**, not only `task_finished`, so a process killed mid-attempt never drops completed iterations' cost. (A kill between an agent turn and its `iteration_finished` write loses only that in-flight iteration.)

---

## 4. Isolation, Blind Delivery, Feedback Channel & Threat Model

The points below describe what the agent can see, how feedback reaches it, and how agent-written code is contained. The threat model that follows states the limits of that containment.

1. **Blind delivery:** The agent receives only the current task prompt, optional neutral `standing_brief.md`, and the arm's ordered `--context` blocks. Future tasks, `scenarios/`, `hooks.py`, `reference/`, and `tests/` are never mounted or visible in `.workspaces/`.
2. **Gate feedback channel (explicit, symmetric):** After a failed gate, the core-owned **`FeedbackFormatter`** sends a deterministic, size-capped, path-scrubbed summary (max 15 failures) back to the agent. The agent never sees scenario files on disk.
3. **Subprocess isolation & env scrubbing:** Both `python_callable` (smoke) and `python_subprocess` (gate) execute agent-written code in a **fresh child Python process** with a hard wall-clock timeout (default `30s`) and an **allow-listed environment** (`PATH`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=<workspace>`) - never passing `os.environ` or provider API keys.
4. **Hook loading inside child process:** Optional `hooks.py` is loaded via synthetic module isolation **inside the gate child process**, never inside the runner process.
5. **Path containment:** Every path referenced in `suite.json` resolves strictly inside `suite_root`; symlinks or `../` escaping `suite_root` fail fast before snapshotting.
6. **Path privacy:** See [reference/schemas.md §8](reference/schemas.md#8-path-privacy--pathscrubber-invariant) for `PathScrubber` and pinned git identity rules.

### Threat Model & Known Limits (Phase 1)
Blind delivery is enforced against the **agent's tool surface** (path-jailed file tools), **not** against arbitrary Python code executed inside smoke/gate subprocesses. In Phase 1, the child process's environment variables are scrubbed, but its **filesystem and network access are not OS-sandboxed** (container isolation is Phase 4). Scenario payloads are passed via a file outside `cwd` for cheap hardening, but untrusted agents should be run under a disposable OS user or machine.

---

## 5. Snapshot-First Lifecycle, Resume, Fork & Locking

This section follows an experiment from creation to resume and fork. The key idea: the suite is copied once into the experiment directory, and every arm runs only from that copy.

### Experiment Directory Layout

The tree below shows what one experiment directory contains; look at `snapshot/` (frozen input), `treatments/` (per-arm settings), and the local-only folders (`.locks/`, `.logs/`, `.workspaces/`). This is the single canonical home for the experiment output layout:

```text
<runs_root>/<experiment_id>/        # Default <runs_root> = ./agenttrial_runs
├── .gitignore                      # Auto-created on create: ignores .workspaces/, .locks/, and .logs/
├── snapshot/                       # Frozen suite copy (atomic rename; provenance.json written last)
│   ├── suite.json
│   ├── standing_brief.md           # Present if declared by suite.json
│   ├── tasks/
│   ├── scenarios/
│   ├── hooks.py                    # Present only if declared by suite.json
│   └── provenance.json             # Decoupled suite + runner identity
├── treatments/                     # One directory per arm (collision-free even with '.' in IDs)
│   ├── unguided/
│   │   └── treatment.json
│   └── guided/
│       ├── treatment.json
│       └── context/                # Ordered copies from repeatable --context (preserves relative subpaths)
├── .locks/                         # Local (.gitignored) per-(arm, run_id) flock + live state file
│   └── <arm>/
│       ├── <run_id>.lock
│       └── <run_id>.state.json     # Atomic stage/PID/heartbeat metadata (no paths)
├── .logs/                          # Local (.gitignored) always-DEBUG operator logs (never read by report)
│   └── <arm>/<run_id>.log
├── .workspaces/                    # Local (.gitignored) isolated git repos per <arm>/<run_id>
├── code/                           # Clean exported final code (no .git/bytecode)
│   ├── unguided/run-01/
│   └── guided/run-01/
├── run-log.jsonl                   # Append-only schema-validated event stream
└── REPORT.md                       # Generated deterministic summary (leaves human README.md untouched)
```

### Snapshot-First & Atomic Creation
Creating an experiment copies the suite once; later commands only verify that copy.
- On create, write `snapshot/` into a temporary sibling directory, atomically rename it into place, and write `snapshot/provenance.json` **last**. A directory missing `provenance.json` is treated as incomplete (exit `4`).
- On every resume, extend, or fork, re-verify `snapshot/` against `provenance.json` (`sha256`) and exit `5` on mismatch.
- Dirty source suite trees are allowed by default and recorded honestly with `git_dirty: true` (`--require-clean` enforces a clean tree).

### Treatment Identity vs Operational Limits
Settings fall into two groups: those that define an arm (fixed for its life) and those that only bound effort (adjustable on resume). See [ADR-0005](adr/0005-session-limits-resume-and-fork-semantics.md) and [reference/schemas.md §6](reference/schemas.md#6-treatmentv1-treatmentsarmtreatmentjson) for the canonical treatment-identity field list.
- **Treatment identity** is frozen in `treatments/<arm>/treatment.json` and cannot change on resume.
- **Operational limits** (`max_iters`, `max_task_tokens`, `auto_smoke_retries`, `step_cap`, `request_timeout`, `provider_retries`) are logged on every `run-log/v2` `task_started.limits` and may change on resume; `--max-response-tokens` may also be overridden on resume. Any change emits `experiment_note(note_kind="limits_changed")`.

### Resume & Attempt State Machine
The steps below describe how a run proceeds and how it picks up after an interruption or a stall.

1. `agenttrial run` executes selected tasks (`--tasks` range or all remaining) in natural sort order and **stops the arm on the first non-passed task** (engine returns typed outcome; CLI maps stalls to exit `6` and `infra_error` to exit `7`).
2. Every task-scoped event carries a 1-based `attempt` integer.
3. On resume of an existing `(arm, run_id)`:
   - **Load frozen treatment identity directly from `treatments/<arm>/treatment.json`.** Never re-read live `--context` files. Supplying any treatment flag on resume is rejected outright with exit `2` (`E_TREATMENT_FROZEN`).
   - Completed tasks = tasks with a passing `task_finished` event **OR** listed in `forked_from.inherited_task_ids`.
   - Select the first remaining non-completed task.
   - Reset the workspace to `base_commit` recorded on that task's last `task_started` (discarding broken partial edits).
   - Emit `experiment_note(note_kind="task_resumed")` (plus `limits_changed` if limits changed, and `runner_changed` if `runner_version` / `runner_git_commit` changed).
   - Increment `attempt += 1` with fresh iteration and token counters.
4. **Reporting rule:** A task's pass/fail status is its **latest** `task_finished` event; total tokens and cost sum **all `iteration_finished` events**.

`tests/acceptance/test_resume_and_recovery.py` pins the workspace reset, the attempt increment, the `task_resumed` note, and the crashed-attempt cost accounting after a simulated kill.

### Forking an Arm (`--fork-from`, Phase 1)
A fork starts a new arm from the state of an existing arm, either in the same experiment or across experiments. It is a simple model for mid-stream treatment swaps and reusing paid prefixes without mixing unrelated studies into a baseline experiment:
- `--fork-from [<source_exp>/]<arm>[:<run_id>][@<task_id>]` requires the source `(arm, run_id)` lock to be free and the source `.workspaces/<arm>/<run_id>/.git` directory to exist.
- For cross-experiment forks (`source_exp != experiment_id`), verifies matching `suite_sha256` and clones the verified source `snapshot/` automatically when creating a brand-new target experiment without `--suite`.
- Clones the source workspace at the target passed-task commit **preserving full git history** (`git clone --no-hardlinks` equivalent).
- Writes `forked_from` (`experiment_id`, `arm`, `run_id`, `task_id`, `commit`, `inherited_task_ids`) into `treatments/<new_arm>/treatment.json` and emits `experiment_note(note_kind="arm_forked")`.
- Runs strictly from the next task onward using the new arm's treatment and limits. `report` notes `Forked from <source_exp>/<arm> at <task>` (or `Forked from <arm> at <task>` for same-experiment forks) and reports the new arm's own tasks honestly; target experiments remain readable standalone after the source experiment is moved or deleted.

`tests/acceptance/test_snapshot_integrity_and_forks.py` pins the snapshot checks (tampered, incomplete, and before a fork) and that a failed cross-experiment fork (unknown source, different suite, locked source, task not passed) leaves no experiment behind.

### Concurrency & Locking
These rules keep concurrent processes from corrupting an experiment.

- **Experiment create:** exclusive `mkdir` on `<runs_root>/<experiment_id>`; two concurrent creates of the same ID fail with exit `5`.
- **Per-run lock:** `fcntl.flock` on `.locks/<arm>/<run_id>.lock` prevents running the same `(arm, run_id)` twice simultaneously.
- **Append-only log:** every event is written as a single `write()` of one JSON line under `flock`.
- **Report generation:** `REPORT.md` is written to a temp file and atomically renamed into place.

---

## 6. Repository Layout & Dependency Direction

The tree below is the single canonical home for the `agenttrial` repository layout. The dependency diagram after it shows which packages may import which.

```text
agenttrial/
├── AGENTS.md                   # Contributor invariants & DoD (CLAUDE.md -> AGENTS.md)
├── README.md                   # Pitch, offline quickstart, navigation table
├── CHANGELOG.md                # Release history
├── CONTRIBUTING.md             # Contribution guide and development rules
├── llms.txt                    # Index for web-reading AI agents
├── LICENSE                     # MIT
├── pyproject.toml              # uv / ruff / import-linter / hatch build / [project.scripts] -> agenttrial
├── pricing.json                # Versioned optional pricing table keyed by (host, model)
├── scripts/
│   ├── check.sh                # Single DoD gate (tests, lint, types, arch & doc checks)
│   └── hooks/
│       └── require_gatekeep.py # Claude Code PreToolUse hook: no `gh pr create` before a gatekeeper pass
├── schemas/                    # Formal versioned JSON Schemas (5 kinds; released versions never edited)
│   ├── suite/v1.schema.json
│   ├── scenario/v1.schema.json
│   ├── provenance/v1.schema.json
│   ├── treatment/v1..v5.schema.json
│   └── run-log/v1..v2.schema.json
├── examples/
│   └── minimal-v1/             # Toy suite + stub_script.json + AGENTS.md template
├── src/agenttrial/
│   ├── cli.py                  # Composition root: flags, ID validation, adapter wiring, --json, exit codes
│   ├── core/                   # Orchestration (stdlib + contracts only); AGENTS.md + CLAUDE.md folder rules
│   │   ├── engine.py           # ExperimentEngine: pipeline, inner loop, resume, fork
│   │   ├── turn_support.py     # per-turn helpers: token tally, heartbeat, iteration event
│   │   ├── models.py           # Canonical internal models
│   │   ├── schemas.py          # SchemaRegistry + in-memory upcasters
│   │   ├── registry.py         # AdapterRegistry (type discriminator -> factory, config schema)
│   │   ├── validator.py        # Offline suite validation (`agenttrial validate`)
│   │   ├── snapshot.py         # SuiteResolver + Snapshotter (atomic create, sha verification)
│   │   ├── treatment.py        # Treatment build, freeze, and load
│   │   ├── event_log.py        # EventLogger (schema-validated, scrubbed run-log.jsonl)
│   │   ├── feedback.py         # FeedbackFormatter (core-owned gate feedback)
│   │   ├── scrubber.py         # PathScrubber
│   │   ├── locks.py            # flock run locks + live state file
│   │   └── logging_setup.py    # Operator logging and --log-http wire logs
│   ├── contracts/              # 5 Protocol interfaces, frozen dataclasses, defaults.py (stdlib only); folder rules
│   ├── adapters/               # Adapters (independent of each other) + prompt/tool schema assets; folder rules
│   └── report/                 # Deterministic CLI + REPORT.md generator
├── tests/                      # Folder rules in AGENTS.md + CLAUDE.md
│   ├── contracts/              # Parametrized contract tests, contract_surface.json, hygiene & denylist
│   ├── core/                   # Unit tests for core plumbing (snapshot, scrubber, locks, registry, logging)
│   ├── schemas/                # Schema hashes & upcasts, registry, docs links/anchors/examples/CLI parse
│   ├── integration/            # 100%-stub engine, resume, fork, fault & CLI tests
│   ├── architecture/           # Fitness checks: invariant/ADR-to-check mapping, term and size ratchets (baseline.json), doc facts
│   ├── acceptance/             # Engine requirements through the 5 protocols only (blind delivery, state table, recovery, tamper, forks, isolation, privacy), using fakekit
│   ├── fakekit/                # Contract-verified fakes for Workspace, Agent, SmokeCheck, Gate, Metrics + engine harness
│   ├── wiring/                 # Real executable and loopback direct_api end-to-end (exit codes, --json purity, locks, HTTP)
│   ├── compat/                 # Frozen runs from every release (v0.1.0 on): status, report, and fork must still read them
│   ├── canary/                 # Out-of-tree Agent, Gate, SmokeCheck and Metrics for a made-up language, public contracts only
│   ├── scripts/                # Contributor tooling tests (gatekeeper hook)
│   ├── skills/                 # Bundled skill invariants
│   └── allowed_deps.txt        # Runtime dependency allow-list
├── .claude/                    # Also reachable as .agents/ (symlink)
│   ├── settings.json           # Shared Claude Code hooks (pre-PR gatekeeper check)
│   ├── agents/gatekeeper.md    # Reviewer agent that runs the gatekeep skill
│   └── skills/                 # Vendor-agnostic skills: suite-design, run-experiment (users); gatekeep (contributors)
└── docs/
    ├── README.md               # Docs map
    ├── GLOSSARY.md
    ├── architecture.md         # This file
    ├── roadmap.md              # Deferred items and non-goals
    ├── agents/                 # User/agent playbooks (using, authoring-suites, analyzing-runs)
    ├── reference/              # contracts.md, schemas.md, cli.md, observability.md
    ├── guides/                 # suite-authoring.md, experiments.md
    ├── adapters/               # One focused spec page per adapter
    ├── adr/                    # Append-only Architecture Decision Records (0001-0012)
    └── design/                 # Draft RFCs: proposals, not binding until they become an ADR plus a check
```

### Dependency Direction

Arrows point from importer to imported (enforced by `import-linter` in `pyproject.toml`).

```mermaid
flowchart TD
    CLI["cli.py"] --> CORE["core/"]
    CLI --> REPORT["report/"]
    CLI --> ADAPTERS["adapters/"]
    CORE --> CONTRACTS["contracts/<br/>(stdlib only)"]
    REPORT --> CONTRACTS
    ADAPTERS -. "implements" .-> CONTRACTS
```

- `core/` resolves adapters strictly via `AdapterRegistry` using `type` discriminators; concrete adapters are wired only in `cli.py`.
- `adapters/` stay independent of one another (`import-linter` `independence` contract) and never read raw suite dicts.
- `contracts/` imports only the standard library (`test_contracts_imports_are_stdlib_or_internal`).
- `src/agenttrial/` contains zero domain-specific identifiers (`test_src_has_no_forbidden_terms`).
- These rules are invariants `INV-02` and `INV-03` in [AGENTS.md](../AGENTS.md) ([ADR-0010](adr/0010-invariant-governance-and-gatekeeper.md)).
