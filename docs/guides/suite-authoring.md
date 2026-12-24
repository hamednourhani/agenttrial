# Guide: Authoring a Treatment-Neutral Suite Pack

> **Status:** Normative
> **Read this when:** Creating or validating a Suite Pack in a separate repository (e.g., `agenttrial-suites`).
> **Source of truth:** Schemas live in [../reference/schemas.md](../reference/schemas.md); `python_subprocess` scenario rules live in [../adapters/python-subprocess-gate.md](../adapters/python-subprocess-gate.md).

---

## 1. Layout of a Suite Pack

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

1. **Treatment-neutral:** Keep guides, `--context` files, model choices, agent adapters, and token caps completely out of `suite.json`. Supply them at run time so the same Suite Pack tests arbitrary A/B arms without editing the suite repo.
2. **Adapter-owned config blocks:** `suite.json` has no top-level `runtime` object. Put Python-specific fields (`package_name`, `target`, `timeout_seconds`, `invariant_hook`) inside `smoke_check` and `gate`. See [../reference/schemas.md §3](../reference/schemas.md#3-suitev1-language-agnostic-manifest).
3. **1:1 task and scenario pairing:** Every task prompt file stem (`^[A-Za-z0-9_-]+$`) pairs 1:1 with a scenario file of the same stem (`tasks/task_01.md` <-> `scenarios/task_01.json`). Files are ordered by natural sort.
4. **Black-box edge behavior only:** Test observable contracts through the suite's entrypoint - never internal class names, module layout, or unit tests.
5. **Determinism (with explicit `max_duration_ms` note):** Avoid random IDs, live network calls, or current-time dependencies. The one allowed wall-clock exception is an optional scenario `max_duration_ms` performance budget, which is measured inside the gate child process and flagged distinctly as `Failure(kind="perf_budget")` so readers can separate timing variance from behavioral failures.
6. **Intentional reversals use `supersedes`:** When a later task intentionally reverses an earlier requirement, list the retired scenario ID (`"task_XX:name"`) in `supersedes`. `agenttrial validate` verifies every target exists, belongs to an **earlier** task, and that scenario IDs are unique (no `:` allowed inside `name`).
7. **Mutation-test before freezing:** Confirm that breaking key behaviors in your reference implementation causes the scenario suite to fail.

---

## 3. Optional `hooks.py` Invariant Hook

Declare `"invariant_hook": "hooks.py:audit_invariants"` in the `python_subprocess` gate block. Phase 1 supports at most 1 hook per suite. Exact signature and error-handling rules are in [../adapters/python-subprocess-gate.md §3](../adapters/python-subprocess-gate.md#3-optional-hookspy-signature--safety).

---

## 4. Validate Before Running

```bash
agenttrial validate path/to/my-suite
agenttrial inspect path/to/my-suite --json
```

`validate` checks `suite/v1`, adapter config sub-schemas, `scenario/v1`, natural sort order, 1:1 pairing, unique scenario IDs, `supersedes` earlier-task targets, strict path containment (rejecting `../` or symlinks escaping `suite_root`), and `hooks.py` syntax without executing it or calling any LLM.
