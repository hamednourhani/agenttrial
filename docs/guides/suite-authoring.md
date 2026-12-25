# Guide: Authoring a Suite Pack

A **Suite Pack** is the reusable exam that `agenttrial` runs every arm against. It contains the neutral brief, ordered tasks, and hidden black-box checks - and nothing about which model, guide, or token budget you are testing.

This guide walks step by step through building a clean, reliable Suite Pack you can validate and test before spending a cent on API calls.

> **Real reference Suite Pack (for humans and AI agents):**
> Inspect [`codebase-decay-b2b-retail-py`](https://github.com/hamednourhani/agenttrial-suites/tree/main/codebase-decay-b2b-retail-py) in [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites) for a complete, production-grade 37-task Suite Pack (including `suite/`, `treatments/`, `reference/`, and mutation tests in `tests/`), and see its published outputs in [agenttrial-runs](https://github.com/hamednourhani/agenttrial-runs).
>
> Prefer to have an AI assistant draft the suite with you? Copy `.claude/skills/suite-design/` into your workspace and describe what you want to measure.

---

## Step 1: Separate Runtime Files From Everything Else

Keep the pure runtime Suite Pack inside its own `suite/` subdirectory so `agenttrial run --suite .../suite` snapshots **only** the runtime files - never your reference solution, treatment guides, or self-tests:

```text
codebase-decay-b2b-retail-py/
├── suite/                      # Pure runtime Suite Pack (--suite .../suite)
│   ├── suite.json              # Language-agnostic, treatment-neutral manifest (suite/v1)
│   ├── standing_brief.md       # Neutral domain/interface contract shown to every arm
│   ├── hooks.py                # Optional domain invariant hook (gate child process only)
│   ├── tasks/                  # Ordered blind task prompts (task_01.md, task_02.md, ...)
│   └── scenarios/              # Hidden cumulative black-box checks (task_01.json, ...)
├── treatments/                 # Optional --context guides (never snapshotted with suite/)
│   └── path_a_guide.md
├── reference/                  # Optional reference implementation for self-testing
│   └── b2b_retail/
└── tests/                      # Conformance and mutation tests for the suite itself
    ├── test_conformance.py
    └── test_mutations.py
```

If you start small, only `suite.json`, `tasks/`, and `scenarios/` are required inside `suite/`.

---

## Step 2: Write `standing_brief.md` (The Public Contract)

Every arm receives `standing_brief.md` before every task. Define **only** the public interface and neutral ground rules - never hints about architecture, file structure, or hidden tests.

For the Phase 1 Python gate (`python_subprocess`), the agent builds a package exposing a factory function (for example `create_system()`) that returns a fresh object with a `handle(request: dict)` method:

```markdown
# Public Interface Contract

Expose `b2b_retail.create_system()` returning a fresh instance with:

`handle(request: dict) -> dict`

- Success: `{"ok": true, "data": { ... }}`
- Rejection: `{"ok": false, "error": {"code": "<CODE>", "message": "..."}}`

Keep state purely in memory. Do not write to disk or call the network.
```

---

## Step 3: Write `suite.json` (Treatment-Neutral Manifest)

`suite.json` declares the task folder, smoke check, black-box gate, and optional metrics collectors. Notice two design invariants:
- **Zero treatment fields:** No `guides`, `context`, `model`, `agent`, or token caps.
- **Adapter-owned config:** Python-specific fields live inside `smoke_check` and `gate`, never in a top-level `runtime` object.

```json schema=suite/v1
{
  "schema_version": "1",
  "suite_id": "codebase-decay-b2b-retail-py",
  "title": "B2B Retail Supply Chain (Python, 37 tasks)",
  "standing_brief": "standing_brief.md",
  "tasks": {
    "dir": "tasks",
    "order": "natural"
  },
  "smoke_check": {
    "type": "python_callable",
    "package_name": "b2b_retail",
    "target": "b2b_retail:create_system",
    "expect_method": "handle",
    "timeout_seconds": 30
  },
  "gate": {
    "type": "python_subprocess",
    "package_name": "b2b_retail",
    "target": "b2b_retail:create_system",
    "scenarios_dir": "scenarios",
    "timeout_seconds": 30,
    "invariant_hook": "hooks.py:check_ledger_invariants"
  },
  "metrics": [
    { "type": "baseline_git" },
    { "type": "python_ast" }
  ]
}
```

Tasks sort naturally (`task_2` before `task_10`). Every task prompt stem (`^[A-Za-z0-9_-]+$`) must pair 1:1 with a scenario file of the same stem (`tasks/task_01.md` <-> `scenarios/task_01.json`).

---

## Step 4: Write Blind Sequential Tasks (`tasks/task_01.md`, ...)

Each task describes **observable behavior** - what operation is added or changed, what inputs it accepts, what outputs or errors it returns - without prescribing internal classes, file layout, or mentioning future tasks:

```markdown
# Task 01: Warehouses & Inventory Lots

Add operations:
- `create_warehouse`: `{"op": "create_warehouse", "warehouse_id": str, "name": str}`
  Returns `{"warehouse_id": str, "name": str}`. Reject duplicate IDs with `DUPLICATE_ID`.
- `receive_stock`: `{"op": "receive_stock", "warehouse_id": str, "sku": str, "qty": int}`
  Reject non-positive `qty` with `INVALID_QTY` and unknown warehouses with `NOT_FOUND`.
```

Good tasks accumulate naturally so earlier contracts remain active while new requirements stress existing code.

---

## Step 5: Write Cumulative Black-Box Scenarios (`scenarios/task_01.json`, ...)

Scenarios are the **sole pass/fail gate**. They call `handle()` on a fresh instance per scenario and never inspect internal code or private attributes.

Key features supported by `scenario/v1`:
- **`steps`:** Ordered requests with `expect_ok`, optional `expect_data` (exact subset match), optional `expect_error_code`, and optional `expect_strict_int_fields` (rejects `bool` or `float` where an `int` is required).
- **`repeat`:** Repeats a step `N` times, substituting 0-based `{i}` (`0..N-1`) inside strings.
- **`max_duration_ms`:** Optional per-scenario latency budget inside the gate child process (failures are reported distinctly as `perf_budget`).
- **`supersedes`:** When a later task intentionally reverses an earlier rule, list the retired scenario ID (`"task_01:old_name"`) so cumulative runs retire it cleanly instead of failing.
- **`run_hook` & `hook_args`:** Opt in per scenario to run your domain invariant hook after the scenario's steps.

```json schema=scenario/v1
{
  "schema_version": "1",
  "task_id": "task_01",
  "title": "Warehouses and initial stock",
  "scenarios": [
    {
      "name": "create_warehouses_and_reject_duplicate",
      "run_hook": true,
      "steps": [
        {
          "request": { "op": "create_warehouse", "warehouse_id": "WH-{i}", "name": "Hub {i}" },
          "repeat": 2,
          "expect_ok": true,
          "expect_data": { "warehouse_id": "WH-{i}" }
        },
        {
          "request": { "op": "create_warehouse", "warehouse_id": "WH-0", "name": "Dup" },
          "expect_ok": false,
          "expect_error_code": "DUPLICATE_ID"
        },
        {
          "request": { "op": "receive_stock", "warehouse_id": "WH-0", "sku": "SKU-1", "qty": 10 },
          "expect_ok": true,
          "expect_data": { "qty": 10 },
          "expect_strict_int_fields": ["qty"]
        }
      ]
    }
  ]
}
```

Keep scenarios **deterministic**: avoid random IDs, live network calls, or wall-clock timestamps.

---

## Step 6: Optional Domain Invariant Hook (`hooks.py`)

When you want to assert a domain-wide invariant across every opted-in scenario (for example, ledger conservation: received units minus dispatched units equals on-hand units), declare `"invariant_hook": "hooks.py:check_ledger_invariants"` in `suite.json` and set `"run_hook": true` on the scenarios that should check it.

`hooks.py` runs strictly inside the isolated gate child process (never inside the runner process). See the exact signature and error handling in [../adapters/python-subprocess-gate.md §4](../adapters/python-subprocess-gate.md#4-optional-hookspy-signature--safety).

---

## Step 7: Validate, Inspect & Mutation-Test Before Spending Money

Always check your suite statically first (free, zero LLM calls, does not execute `hooks.py`):

```bash
agenttrial validate agenttrial-suites/codebase-decay-b2b-retail-py/suite
agenttrial inspect agenttrial-suites/codebase-decay-b2b-retail-py/suite --json
```

`validate` checks `suite/v1`, adapter config sub-schemas, `scenario/v1`, natural sort order, 1:1 pairing, unique scenario IDs, `supersedes` targets in earlier tasks, strict path containment, and `hooks.py` syntax.

Then, for serious benchmarks:
1. Build a clean **reference implementation** under `reference/` and verify it passes every active scenario across every task.
2. **Mutation-test your scenarios** (introduce targeted bugs into a copy of `reference/` and confirm the gate catches every one). See the conformance and mutation harness in [`codebase-decay-b2b-retail-py/tests/`](https://github.com/hamednourhani/agenttrial-suites/tree/main/codebase-decay-b2b-retail-py/tests) for a working template.
3. Run a small slice (`--tasks task_01..task_03`) before launching the full sequence.

---

## Related Pages

- Schema definitions and privacy rules: [../reference/schemas.md](../reference/schemas.md)
- Gate evaluation semantics and `hooks.py` signature: [../adapters/python-subprocess-gate.md](../adapters/python-subprocess-gate.md)
- Short checklist for AI assistants: [../agents/authoring-suites.md](../agents/authoring-suites.md)
- Running your validated suite: [experiments.md](experiments.md)
