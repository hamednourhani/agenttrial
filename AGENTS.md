# Agent & Contributor Instructions — `agenttrial`

Read this file automatically when starting any session in this repository. (`CLAUDE.md` is a symlink to this file.)

## 1. Read First

Before proposing changes, writing code, or modifying schemas/contracts, read the relevant authoritative docs:

1. [docs/architecture.md](docs/architecture.md) — Core pipeline, the 5 architectural seams, snapshot-first lifecycle, and repo layout.
2. [docs/contracts.md](docs/contracts.md) — The 5 pluggable `Protocol` boundaries (`Workspace`, `Agent`, `SmokeCheck`, `Gate`, `Metrics`), `AdapterRegistry`, layered metrics, and required contract tests.
3. [docs/schemas.md](docs/schemas.md) — Schema Registry, in-memory upcaster, and all 4 versioned JSON Schemas (`suite`, `provenance`, `treatment`, `run-log`).
4. [docs/suite-authoring.md](docs/suite-authoring.md) — Black-box contract rules, treatment-neutral Suite Packs, path containment, and optional `hooks.py`.
5. [docs/cli-and-workflows.md](docs/cli-and-workflows.md) — CLI commands, `--runs-root` precedence, `--context` semantics, `--json` skill contract, and exit codes.
6. [docs/roadmap.md](docs/roadmap.md) — Phased scope boundaries (what belongs in Phase 1 vs. deferred phases).
7. [docs/adr/README.md](docs/adr/README.md) — Locked Architecture Decision Records (`ADR-0001` through `ADR-0004`).

---

## 2. Non-Negotiable Architectural Principles

1. **Black-box edge behavior is the sole gate.** Never gate on internal code structure, unit tests, or structural fitness metrics. Structural/codebase metrics are always optional and non-gating.
2. **Extensibility is the #1 architectural characteristic.** Keep the core small and strictly decoupled behind typed `Protocol` contracts, canonical dataclasses, and formal JSON Schemas. Never hardcode domain logic, language assumptions, or specific agent vendors inside `src/agenttrial/core/`.
3. **Phased delivery, contract-tested from Phase 1.** Ship **one concrete adapter** per extension point in Phase 1 (`local_git`, `direct_api`, `python_callable`, `python_in_process`, plus `baseline_git` default & `python_ast` optional metrics). Do **not** build speculative multi-language, Docker, UI, or plugin-loader features early. Instead, **prove extensibility by contract-testing every boundary against both real and stub adapters**.
4. **Pure runner repository.** `agenttrial` holds **zero real experiment suites** — only the engine, schemas, tests, docs, and one minimal toy fixture (`examples/minimal-v1/`). Real suites live in separate repositories (e.g., `agenttrial-suites`).
5. **Treatment-neutral suites & `--context`.** Suites contain only the problem and its black-box gate. Never add `guides`, models, skills, or treatment knobs to `suite.json`. All treatments are passed at run time (using `--context` for ordered files/folders) and copied into `treatments/<arm>/context/`.
6. **Schema-first with in-memory upcasting.** Every external input and output validates against a committed JSON Schema in `schemas/`. The core engine consumes only canonical typed objects (e.g., `SuiteSpec`), never raw dicts.
7. **Snapshot-first execution.** On experiment creation, copy the suite once into `<runs_root>/<experiment_id>/snapshot/` and run every arm exclusively against that frozen snapshot. Never read from a live external suite directory after creation.
8. **Zero machine-local absolute paths in persisted artifacts.** Workstation absolute paths (user home directories, absolute checkout prefixes) MUST never be written into `snapshot/provenance.json`, `treatments/`, `run-log.jsonl`, or generated `README.md`.
9. **Honest, unjudged reporting.** Never add pre-judged pass/fail labels or suppress nulls, negatives, stalls, or overhead. Built-in code reports stay minimal and deterministic (`task_finished` summary); deep analysis is left to humans and AI agents inspecting `run-log.jsonl`.

---

## 3. Target Repository Layout & Module Boundaries

```text
agenttrial/
├── AGENTS.md                   # This file (CLAUDE.md -> AGENTS.md)
├── README.md                   # User-facing overview, quickstart, CLI & docs map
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
│   ├── core/                   # Engine loop, canonical models, SchemaRegistry, AdapterRegistry, SuiteResolver, Snapshotter, EventLogger
│   ├── contracts/              # 5 Protocol interfaces + frozen Request/Result dataclasses
│   ├── adapters/               # Phase 1 concrete adapters (1 per seam + baseline_git default metrics)
│   └── report/                 # Minimal deterministic README/summary generator
├── tests/
│   ├── contracts/              # Shared parametrized contract suites (real + stub adapters)
│   ├── schemas/                # Schema validation, upcaster chain, and path-sanitization tests
│   └── integration/            # 100%-stub engine, snapshot-immutability, resume & CLI tests
└── docs/                       # Living architecture, contracts, schemas, suite guide, CLI, roadmap & ADRs
```

### Hard Dependency Rules
- `src/agenttrial/contracts/` depends only on Python stdlib.
- `src/agenttrial/core/` may import `contracts/` and schema/registry utilities — **never** concrete modules under `adapters/`.
- `src/agenttrial/adapters/` implements `contracts/` — adapters do not import each other.
- `src/agenttrial/report/` reads `run-log.jsonl` and provenance/treatment schemas via the Schema Registry — never live agent workspaces.
- `src/agenttrial/cli.py` is a thin shell translating arguments to core calls, echoing resolved storage location/resume hints, and formatting `--json` output and exit codes.
- Zero references to any real domain suite (e.g., `b2b_retail`, `exp01`, ledger bucket prefixes) anywhere inside `src/agenttrial/`.

---

## 4. Definition of Done (Every Change)

Before finishing any PR or implementation step:

1. **Contracts respected:** All boundary changes update `contracts/`, `docs/contracts.md`, and the corresponding shared contract test suite under `tests/contracts/`.
2. **Schemas validated:** Any input/output schema change adds/updates `schemas/<kind>/vN.schema.json`, an in-memory upcaster if versioned, `docs/schemas.md`, and `tests/schemas/`.
3. **Zero domain leaks & zero local paths:** Automated tests verify no domain-specific identifiers in `src/agenttrial/` and no workstation home paths in persisted artifacts.
4. **Living docs updated in the same change:** Code, docstrings, `docs/`, and ADRs (when making architectural decisions) stay strictly in sync.
5. **CLI & `--json` parity:** Any new or modified CLI flag/command updates `docs/cli-and-workflows.md` and `tests/integration/`.

---

## 5. Pre-Push Security & Hygiene Checklist

Before pushing to GitHub, verify:
- No API keys, tokens, or credentials (`.env`, `sk-`, `AIza`, `ghp_`, `gho_`, `PRIVATE KEY`, `Bearer `, hardcoded `*_API_KEY=`).
- No workstation absolute paths (user home directories) in committed docs, tests, or fixtures.
- No generated `agenttrial_runs/`, `.workspaces/`, `__pycache__/`, `*.pyc`, or `.pytest_cache/` artifacts tracked.
- No confidential/employer names or internal URLs.
- All relative Markdown links resolve cleanly.
