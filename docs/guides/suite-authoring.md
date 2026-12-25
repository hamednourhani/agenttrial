# Guide: Authoring a Treatment-Neutral Suite Pack

This guide explains how to build a Suite Pack: the directory of tasks and black-box tests that an experiment runs against. It covers the file layout, the rules a suite must follow, and how to validate it before spending money. It is for suite authors working in a separate repository (e.g., `agenttrial-suites`). Terms such as task, scenario, and snapshot are defined in the [glossary](../GLOSSARY.md).

---

## 1. Layout of a Suite Pack

A Suite Pack is a plain directory. Only `suite.json`, `tasks/`, and `scenarios/` are essential; the rest is optional:

```text
my-suite/
├── suite.json              # Language-agnostic, treatment-neutral manifest (suite/v1)
├── standing_brief.md       # Optional neutral domain/API brief visible to every arm
├── tasks/                  # Ordered blind task prompts (natural sort: task_2 before task_10)
│   ├── task_01.md
│   └── task_02.md
├── scenarios/              # Cumulative black-box acceptance files (never mounted in workspaces)
│   ├── task_01.json
│   └── task_02.json
├── hooks.py                # Optional domain invariant hook (loaded inside gate child process)
├── reference/              # Optional reference solution (excluded from snapshot/ and workspaces)
└── tests/                  # Optional suite self-tests (excluded from snapshot/ and workspaces)
```

---

## 2. Core Authoring Rules

Follow these rules when writing a suite. `validate` (section 4) enforces many of them.

1. **Treatment-neutral:** Keep guides, `--context` files, model choices, agent adapters, and token caps completely out of `suite.json`.
2. **Adapter-owned config blocks:** `suite.json` has no top-level `runtime` object. Put Python-specific fields (`package_name`, `target`, `expect_method`, `timeout_seconds`, `invariant_hook`) inside `smoke_check` and `gate`, and optional `python_ast` settings inside `metrics[]`.
3. **1:1 task and scenario pairing:** Every task prompt file stem (`^[A-Za-z0-9_-]+$`) pairs 1:1 with a scenario file of the same stem (`tasks/task_01.md` <-> `scenarios/task_01.json`). Files are ordered by natural sort.
4. **System under test contract:** `target()` returns a fresh object per scenario exposing `handle(request: dict) -> {"ok": bool, "data": ..., "error": {"code", "message"}}`. Document this clearly in `standing_brief.md`.
5. **Black-box edge behavior only:** Test observable contracts through `handle()` - never internal class names, module layout, or unit tests.
6. **Determinism (with explicit `max_duration_ms` note):** Avoid random IDs, live network calls, or current-time dependencies. Optional scenario `max_duration_ms` is measured inside the gate child process and flagged distinctly as `Failure(kind="perf_budget", step_index=None)`.
7. **`scenario/v1` rules:** Include `"schema_version": "1"`, optional top-level `"title"`, opt-in `"run_hook": true` (plus optional `"hook_args"`), and 0-based `{i}` for `"repeat"`. See the tagged example in [../reference/schemas.md §4](../reference/schemas.md#4-scenariov1-python_subprocess-gate-input).
8. **Intentional reversals use `supersedes`:** When a later task reverses an earlier requirement, list the retired scenario ID (`"task_XX:name"`) in `supersedes`. `validate` ensures every target exists in an earlier task and scenario IDs are unique (no `:` in `name`).
9. **Mutation-test before freezing:** Confirm breaking key behaviors in your reference implementation causes the scenario suite to fail.

---

## 3. Add an Optional `hooks.py` Invariant Hook

A hook lets you check a domain invariant on the system under test. To use one, declare `"invariant_hook": "hooks.py:audit_invariants"` in the `python_subprocess` gate block and opt in per scenario with `"run_hook": true` (passing any hook-specific options via `"hook_args"`). Phase 1 supports at most 1 hook per suite. Exact signature and error handling: [../adapters/python-subprocess-gate.md §4](../adapters/python-subprocess-gate.md#4-optional-hookspy-signature--safety).

---

## 4. Validate Before Running

Always validate a suite before running it. These commands check the suite and print its tasks and adapters:

```bash
agenttrial validate path/to/my-suite
agenttrial inspect path/to/my-suite --json
```

`validate` checks `suite/v1`, adapter config sub-schemas, `scenario/v1`, natural sort order, 1:1 pairing, unique scenario IDs, `supersedes` earlier-task targets, strict path containment, and `hooks.py` syntax without executing it or calling any LLM.

---

## Related pages

Schemas live in [../reference/schemas.md](../reference/schemas.md); `python_subprocess` scenario rules live in [../adapters/python-subprocess-gate.md](../adapters/python-subprocess-gate.md). Those pages are the source of truth. A shorter checklist version of this guide is in [../agents/authoring-suites.md](../agents/authoring-suites.md).
