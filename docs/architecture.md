# Architecture

> **Status:** Authoritative design specification (pre-implementation baseline)
> **Related docs:** [contracts.md](contracts.md) · [schemas.md](schemas.md) · [suite-authoring.md](suite-authoring.md) · [cli-and-workflows.md](cli-and-workflows.md) · [roadmap.md](roadmap.md) · [adr/README.md](adr/README.md)

---

## 1. Product Positioning

**`agenttrial`** is a **controlled, reproducible, longitudinal A/B experiment runner for AI coding setups**.

Unlike single-shot coding benchmarks (one prompt, pass or fail), `agenttrial` executes an ordered sequence of blind requirements (`T01 -> T0N`) against an agent's own accumulating codebase — measuring **external black-box pass/fail, extension cost (`cost_usd`, tokens, iterations, wall time), and regression risk** across arbitrary treatment arms (e.g., unguided vs. `--context`, different models, different skills, or different coding agents).

### What `agenttrial` Is Not
- Not a general-purpose coding agent or IDE plugin.
- Not a hosted evaluation SaaS, database, or public leaderboard.
- Not a repository of real benchmark suites (suites live externally in dedicated repos such as `agenttrial-suites`).

---

## 2. Foundational Architectural Principles

1. **Extensibility is the #1 architectural characteristic.**
   The core engine is intentionally small and organized around explicit typed contracts (`Protocol` interfaces), canonical dataclasses, and formal JSON Schemas — with **zero hardcoded domain, language, or agent-vendor logic**.
2. **Phased delivery, contract-tested from Phase 1.**
   Phase 1 ships **one concrete implementation** per extension point (local git workspace, direct API agent, Python callable smoke check, Python in-process gate, plus `baseline_git` default and `python_ast` optional metrics). Every boundary is **contract-tested against both the real adapter and a stub adapter** from day one, proving plug-and-play works before building a second real adapter.
3. **Schema-first + deterministic CLI tooling.**
   Every external input and output is governed by a versioned JSON Schema in `schemas/`. Read/check CLI commands expose deterministic `--json` output and predictable exit codes so both humans and future LLM agent skills can orchestrate experiments without scraping prose.
4. **Pure runner + separate suites repository.**
   `agenttrial` contains zero real domain suites — only the engine, schemas, contract/integration tests, docs, and one tiny toy fixture (`examples/minimal-v1/`).
5. **Living documentation alongside code.**
   Architecture docs, contracts, schemas, ADRs, roadmap, and `AGENTS.md` evolve in lockstep with code so human contributors and AI agents always work inside explicit boundaries.

---

## 3. Fixed Longitudinal Pipeline

The outer orchestration loop is intentionally **fixed** — we generalize the *inputs, schemas, and pluggable adapters*, not the outer workflow graph, until real experiments force a change.

```mermaid
flowchart LR
    A["1. Resolve & Snapshot<br/>(once on create)"] --> B["2. Prepare Workspace<br/>(Workspace)"]
    B --> C["3. Run Agent<br/>(Agent)"]
    C --> D["4. Auto Smoke Check<br/>(SmokeCheck)"]
    D -->|fail| C
    D -->|pass| E["5. Black-Box Gate<br/>(Gate)"]
    E -->|fail + retry budget| C
    E -->|pass or stalled| F["6. Collect Metrics<br/>(Metrics, optional)"]
    F --> G["7. Event Log & Export<br/>(EventLogger + export_clean)"]
    G --> H["8. Minimal Report<br/>(deterministic README)"]
```

### Stage-by-Stage Responsibilities

| Stage | Responsibility | Hard Invariant |
| --- | --- | --- |
| **1. Resolve & Snapshot** | Validate `suite.json` via Schema Registry, enforce path containment, copy runtime files once into `snapshot/`, write `snapshot/provenance.json`. | Skipped on resume/extend — always reads from frozen `snapshot/`. |
| **2. Prepare Workspace** | Create or reset an isolated git repo under `.workspaces/<arm>/<run_id>/`. | Never mounts `scenarios/`, `hooks.py`, `reference/`, or `tests/`. |
| **3. Run Agent** | Execute task prompt (+ neutral `standing_brief`, ordered `--context` blocks, and any retry feedback) inside token/iteration budgets. | Emits universal core `ExecutionTelemetry` + optional namespaced `extensions`. |
| **4. Auto Smoke Check** | Run a neutral compile/boot check (zero scenarios revealed). | Catches syntax/import/boot errors cheaply before full gate evaluation. |
| **5. Black-Box Gate** | Run cumulative scenarios for `T01..TN` (plus optional `hooks.py` invariant hook). | **Sole pass/fail authority.** Supports `"supersedes"` for intentional requirement reversals. |
| **6. Collect Metrics** | Run default `baseline_git` and/or selected optional collectors (e.g., `python_ast`). | **Always optional and non-gating.** Failures mark metrics unavailable, never fail a task. |
| **7. Event Log & Export** | Append schema-validated events to `run-log.jsonl` and export clean final code (no `.git/`, no bytecode) to `code/<arm>/<run_id>/`. | Zero workstation absolute paths in any persisted file. |
| **8. Minimal Report** | Deterministically filter `task_finished` events to render summary tables in `README.md`. | Honest unjudged reporting; deep narrative analysis stays outside the core renderer. |

---

## 4. The Five Core Architectural Seams

All future flexibility rests on five deliberately small, explicit seams:

| Seam | What It Decouples | Detailed Spec |
| --- | --- | --- |
| **1. Versioned Suite Pack Schema & Registry** | Domain/language config from the runner; schema evolution from git-pinned suites. | [schemas.md](schemas.md) · [ADR-0002](adr/0002-versioned-schemas-and-in-memory-upcaster.md) |
| **2. Core Pluggable Contracts** | Orchestration loop from concrete `Workspace`, `Agent`, `SmokeCheck`, `Gate`, and `Metrics` implementations. | [contracts.md](contracts.md) · [ADR-0004](adr/0004-pluggable-contracts-and-event-stream-telemetry.md) |
| **3. Local Suite Resolution & Snapshot-First Experiments** | Live external suites from active experiments; supports N arbitrary arms × K runs and resume by `experiment_id`. | [suite-authoring.md](suite-authoring.md) · [ADR-0003](adr/0003-snapshot-first-experiments-and-treatment-neutral-suites.md) |
| **4. Decoupled Provenance & Event-Stream Telemetry** | Suite identity vs. runner identity; minimal deterministic reports vs. deep AI-agent analysis; `--context` snapshots; path hygiene. | [schemas.md](schemas.md) · [ADR-0004](adr/0004-pluggable-contracts-and-event-stream-telemetry.md) |
| **5. Installable CLI, `--json` Skill Surface & Living Docs** | Running from any directory without sibling-repo assumptions; deterministic machine-readable outputs for future agent skills. | [cli-and-workflows.md](cli-and-workflows.md) |

---

## 5. Snapshot-First Experiment Lifecycle

### Why Snapshot-First?
Reading directly from a live external suite directory creates silent mid-experiment drift (if Arm 1 runs today and the suite repo changes tomorrow before Arm 2 runs) and forces rigid dirty-tree blockers during local iteration.

`agenttrial` solves both **by design**:
1. **Create once:** On experiment creation, copy the suite's runtime files once into `<runs_root>/<experiment_id>/snapshot/` and record exact origin metadata (`suite_id`, `git_commit`, `git_dirty`, `sha256`, `schema_version`) in `snapshot/provenance.json`.
2. **Execute exclusively from `snapshot/`:** Every arm and every run in that experiment reads only from `snapshot/` — never from the live external suite directory again.
3. **Dirty working trees are recorded honestly, not blocked by default:** If the source suite repo has uncommitted edits, those exact on-disk files are frozen inside `snapshot/` and `git_dirty: true` is recorded in `provenance.json` (an optional `--require-clean` flag supports strict publication runs).

### Mechanically Linked `experiment_id`
- Users may supply `--experiment-id <id>` (e.g., `b2b-py-model-check`) or omit it to auto-generate a unique `exp_<unique_id>` (e.g., `exp_20261224_a1b2c3`).
- Every artifact — root directory, `snapshot/provenance.json`, `treatments/<arm>.json`, `.workspaces/<arm>/<run_id>/`, `code/<arm>/<run_id>/`, every `run-log.jsonl` event, and `README.md` — is keyed by that exact `experiment_id`.
- Resuming or adding another arm requires only `--experiment-id <id>` (no need to pass `--suite` again).

### Create vs. Resume / Extend Flow

```text
CREATE: agenttrial run --suite ../agenttrial-suites/b2b-retail-py --arm unguided [--experiment-id my-exp]
  1. Resolve experiment_id (use --experiment-id or generate exp_<unique_id>; fail if already exists)
  2. SuiteResolver validates schema (Seam 1) + enforces strict path containment
  3. Snapshot runtime files ONCE -> <runs_root>/<experiment_id>/snapshot/ + provenance.json
  4. Snapshot arm treatment -> treatments/unguided.json (+ treatments/unguided/context/ if --context)
  5. Execute tasks in .workspaces/unguided/run-01/ against snapshot/
  6. Export clean code -> code/unguided/run-01/ ; append events -> run-log.jsonl ; emit README.md

RESUME / EXTEND: agenttrial run --experiment-id <id> --arm <name> [--run-id run-01]
  1. Locate <runs_root>/<experiment_id>/ (fail with non-zero exit if missing)
  2. Load frozen snapshot/ (never touches the live external suite directory)
  3. Verify treatment matches treatments/<arm>.json if resuming an existing (arm, run_id)
  4. Resume pending tasks or launch a new arm/run -> update .workspaces/, code/, run-log.jsonl, README.md
```

### Experiment Output Directory Layout

```text
<runs_root>/<experiment_id>/        # Default <runs_root> = ./agenttrial_runs
├── snapshot/                       # Frozen suite copy (immutable once created)
│   ├── suite.json
│   ├── standing_brief.md           # Present if declared by suite.json
│   ├── tasks/
│   ├── scenarios/
│   ├── hooks.py                    # Present only if declared by suite.json
│   ├── fitness.json                # Present only if declared by suite.json
│   └── provenance.json             # Decoupled suite + runner identity
├── treatments/                     # Frozen treatment config per arm (arbitrary N arms)
│   ├── unguided.json
│   ├── guided.json
│   └── guided/
│       └── context/                # Ordered copied files from --context
│           ├── 01_AGENTS.md
│           └── 02_architecture.md
├── .workspaces/                    # LOCAL (.gitignored) — live git repos for churn & resume
│   ├── unguided/run-01/
│   └── guided/run-01/
├── code/                           # Clean exported final code (publishable; no .git/bytecode)
│   ├── unguided/run-01/
│   └── guided/run-01/
├── run-log.jsonl                   # Append-only schema-validated event stream
└── README.md                       # Minimal deterministic summary report
```

---

## 6. Isolation, Blind Delivery & Privacy Invariants

1. **Blind delivery:** Only the current task prompt, optional neutral `standing_brief.md`, and the arm's `--context` blocks are given to the agent. Future tasks, `scenarios/`, `hooks.py`, `reference/`, and `tests/` are never mounted or visible in `.workspaces/`.
2. **Path containment:** Every path referenced in `suite.json` must resolve strictly inside `suite_root`. Symlinks or `../` segments escaping `suite_root` fail fast before snapshotting.
3. **Isolated `hooks.py` loading:** Optional suite invariant hooks are loaded via `importlib.util.spec_from_file_location` under a synthetic module name — avoiding `sys.path` pollution and module-cache collisions across runs or suites.
4. **Fair neutral tooling:** All arms in a comparison receive identical workspace tools and smoke-check behavior (no hidden scenario hints, no unit-test leakage).
5. **Privacy & portability:** Workstation absolute paths (user home directories, absolute checkout prefixes) MUST never be persisted into `snapshot/provenance.json`, `treatments/`, `run-log.jsonl`, or `README.md`.

---

## 7. Target Repository Layout & Dependency Rules

```text
agenttrial/
├── AGENTS.md                   # Operating rules for humans & AI agents (CLAUDE.md -> AGENTS.md)
├── README.md                   # Overview, quickstart, CLI table, docs map
├── LICENSE                     # MIT
├── pyproject.toml              # [project.scripts] -> agenttrial CLI entrypoint
├── schemas/                    # Formal versioned JSON Schemas
│   ├── suite/v1.schema.json
│   ├── provenance/v1.schema.json
│   ├── treatment/v1.schema.json
│   └── run-log/v1.schema.json
├── examples/
│   └── minimal-v1/             # Single tiny toy suite (living CI fixture + copy-paste reference)
├── src/agenttrial/
│   ├── cli.py                  # Thin CLI layer (flags, exit codes, --json, location echo)
│   ├── core/                   # Engine loop, canonical models, SchemaRegistry, AdapterRegistry,
│   │                           # SuiteResolver, Snapshotter, EventLogger
│   ├── contracts/              # 5 Protocol interfaces + frozen Request/Result dataclasses
│   ├── adapters/               # Phase 1: 1 concrete adapter per contract + baseline_git default metrics
│   └── report/                 # Minimal deterministic README/summary generator
├── tests/
│   ├── contracts/              # Shared parametrized contract suites (real + stub adapters)
│   ├── schemas/                # Valid/invalid schema, upcaster, and path-sanitization tests
│   └── integration/            # 100%-stub engine, snapshot-immutability, resume & CLI tests
└── docs/
    ├── architecture.md         # This document
    ├── contracts.md            # 5 pluggable boundaries & contract tests
    ├── schemas.md              # 4 JSON Schemas, upcaster & examples
    ├── suite-authoring.md      # Treatment-neutral Suite Pack authoring guide
    ├── cli-and-workflows.md    # CLI reference, --context, --json & recipes
    ├── roadmap.md              # Phased roadmap & non-goals
    └── adr/                    # Architecture Decision Records
```

### Dependency Direction
```text
cli.py ──▶ core/ ──▶ contracts/ ──▶ (stdlib only)
             │            ▲
             │            │ implements
             ▼            │
          report/     adapters/
```
- `core/` **never** imports concrete modules under `adapters/` — it resolves them strictly through `AdapterRegistry` using `type` discriminators.
- `adapters/` **never** import one another.
- `src/agenttrial/` contains **zero** references to any real domain suite (e.g., `b2b_retail`).
