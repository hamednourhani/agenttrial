# Guide: Authoring a Suite Pack

A **Suite Pack** is the reusable exam that `agenttrial` runs every arm against. It contains the neutral interface brief, ordered tasks, and hidden black-box checks - and nothing about which model, guide, or token budget you are testing.

Follow Steps 1 to 8 below to build a working 2-task Suite Pack called **`b2b-demo`**. You will start by creating the `b2b-demo/` folder and moving into it (`cd b2b-demo`), so every path in Steps 2 to 8 is relative to `b2b-demo/` (for example, `suite/standing_brief.md` means `b2b-demo/suite/standing_brief.md`). At the end, you will see the complete folder tree with every file created.

> **Real published reference (for humans and AI agents):**
> Inspect [`codebase-decay-b2b-retail-py`](https://github.com/hamednourhani/agenttrial-suites/tree/main/codebase-decay-b2b-retail-py) in [agenttrial-suites](https://github.com/hamednourhani/agenttrial-suites) for a full 37-task Suite Pack (including `suite/`, `treatments/`, `reference/`, and mutation tests in `tests/`), and see its published outputs in [agenttrial-runs](https://github.com/hamednourhani/agenttrial-runs).
>
> Prefer to have an AI assistant draft the suite with you? Copy `.claude/skills/suite-design/` into your workspace and describe what you want to measure.

---

## Step 1: Create the `b2b-demo` Folder and Subdirectories

Here we want to create a Suite Pack named `b2b-demo`. First create the `b2b-demo/` folder and move into it, then create its subdirectories. Notice that the pure runtime files live inside `suite/` so `agenttrial run --suite suite` snapshots **only** the runtime files - never your treatment guides, reference code, or self-tests:

```bash
mkdir -p b2b-demo && cd b2b-demo
mkdir -p suite/tasks suite/scenarios treatments reference tests
```

From here on, every command and file path is relative to `b2b-demo/`. Only `suite/suite.json`, `suite/tasks/`, and `suite/scenarios/` are strictly required; everything else is optional.

---

## Step 2: Create `suite/standing_brief.md`

Put the public contract here. Every arm sees this file before every task, so include **only** the interface and neutral ground rules - never hints about file layout, design patterns, or hidden tests.

For the Python gate (`python_subprocess`), the agent builds a package exposing a factory function (`create_system()`) that returns a fresh object with a `handle(request: dict)` method.

For any other language (Go, Java, TypeScript, ...), use the `command` smoke check and gate instead: the agent builds a program that reads one JSON request per line on stdin and writes one JSON response per line on stdout, and the suite names the build and run commands. The scenario files are the same. See [../adapters/command.md](../adapters/command.md) and the `examples/minimal-go`, `examples/minimal-java` and `examples/minimal-typescript` suites.

**Create file:** `suite/standing_brief.md`

```markdown
# Public Interface Contract

Expose `b2b_retail.create_system()` returning a fresh instance with:

`handle(request: dict) -> dict`

- Success: `{"ok": true, "data": { ... }}`
- Rejection: `{"ok": false, "error": {"code": "<CODE>", "message": "..."}}`

Keep state purely in memory. Do not write to disk or call the network.
```

---

## Step 3: Create `suite/suite.json`

`suite.json` connects the task folder, smoke check, black-box gate, and optional metrics collectors. Two rules keep experiments fair:
- **Zero treatment fields:** never put guides, context paths, models, agents, or token caps here.
- **Adapter-owned config:** Python-specific settings (`package_name`, `target`, `timeout_seconds`, `invariant_hook`) live inside `smoke_check` and `gate`, never in a top-level `runtime` object.

**Create file:** `suite/suite.json`

```json schema=suite/v1
{
  "schema_version": "1",
  "suite_id": "b2b-demo",
  "title": "B2B Inventory Demo (Python, 2 tasks)",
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
    "invariant_hook": "hooks.py:check_invariants"
  },
  "metrics": [
    { "type": "baseline_git" },
    { "type": "python_ast" }
  ]
}
```

Tasks run in natural sort order (`task_2` before `task_10`). If you do not create `hooks.py` (Step 6), set `"invariant_hook": null`.

---

## Step 4: Create Two Sequential Task Prompts (`suite/tasks/`)

Each task prompt describes **observable behavior only** (operations, inputs, outputs, and error codes). Never prescribe internal class names, module layout, or hint at future tasks. Every task stem (`task_01`, `task_02`) must match a scenario file of the exact same stem in `suite/scenarios/`.

### Task 1 (foundation)

**Create file:** `suite/tasks/task_01.md`

```markdown
# Task 01: Warehouses and Initial Stock

Add two operations:

- `create_warehouse`: `{"op": "create_warehouse", "warehouse_id": str, "name": str}`
  Returns `{"warehouse_id": str, "name": str}`. Reject duplicate IDs with `DUPLICATE_ID`.
- `receive_stock`: `{"op": "receive_stock", "warehouse_id": str, "sku": str, "qty": int}`
  Adds `qty` units to the warehouse/SKU balance and returns `{"warehouse_id": str, "sku": str, "qty": int}` (new total).
  Reject unknown warehouses with `NOT_FOUND`, and reject `qty <= 0` with `INVALID_QTY`.
```

### Task 2 (builds on Task 1 and changes one earlier rule)

**Create file:** `suite/tasks/task_02.md`

```markdown
# Task 02: Reservations and Updated Stock Error Code

Add a reservation operation that builds on existing warehouses and stock:

- `reserve_stock`: `{"op": "reserve_stock", "warehouse_id": str, "sku": str, "qty": int}`
  Decreases available stock and returns `{"warehouse_id": str, "sku": str, "available": int}`.
  Reject unknown warehouses with `NOT_FOUND`, `qty <= 0` with `INVALID_QTY`, and insufficient stock with `INSUFFICIENT_STOCK`.

Rule change:
- `receive_stock` with `qty <= 0` must now return error code `NEGATIVE_OR_ZERO_QTY` instead of `INVALID_QTY`.
```

Notice how Task 2 naturally tests **accumulation** (Task 1 still has to work) and an **intentional rule change** (handled in Step 5 with `supersedes`).

---

## Step 5: Create Two Matching Scenario Files (`suite/scenarios/`)

Scenarios are hidden from the agent and are the **sole pass/fail gate**. Each scenario runs against a fresh `create_system()` instance and checks observable `handle()` responses only.

Keep scenarios **deterministic**: avoid random IDs, live network calls, or current-time dependencies.

### Scenario file for Task 1

**Create file:** `suite/scenarios/task_01.json`

This file demonstrates `repeat` (0-based `{i}` substitution), `expect_error_code`, `expect_strict_int_fields` (rejects `bool`/`float` where an `int` is required), and `run_hook`.

```json schema=scenario/v1
{
  "schema_version": "1",
  "task_id": "task_01",
  "title": "Warehouses and stock receipts",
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
          "request": { "op": "create_warehouse", "warehouse_id": "WH-0", "name": "Duplicate" },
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
    },
    {
      "name": "reject_zero_qty_legacy",
      "steps": [
        {
          "request": { "op": "create_warehouse", "warehouse_id": "WH-0", "name": "Hub 0" },
          "expect_ok": true
        },
        {
          "request": { "op": "receive_stock", "warehouse_id": "WH-0", "sku": "SKU-1", "qty": 0 },
          "expect_ok": false,
          "expect_error_code": "INVALID_QTY"
        }
      ]
    }
  ]
}
```

### Scenario file for Task 2

**Create file:** `suite/scenarios/task_02.json`

This file demonstrates how cumulative checks build on Task 1, how **`supersedes`** retires the old Task 1 scenario (`"task_01:reject_zero_qty_legacy"`) when a rule intentionally changes, and how **`max_duration_ms`** checks latency inside the gate child process.

```json schema=scenario/v1
{
  "schema_version": "1",
  "task_id": "task_02",
  "title": "Reservations and updated error code",
  "scenarios": [
    {
      "name": "reserve_stock_and_updated_qty_error",
      "supersedes": ["task_01:reject_zero_qty_legacy"],
      "max_duration_ms": 1000,
      "run_hook": true,
      "steps": [
        {
          "request": { "op": "create_warehouse", "warehouse_id": "WH-0", "name": "Hub 0" },
          "expect_ok": true
        },
        {
          "request": { "op": "receive_stock", "warehouse_id": "WH-0", "sku": "SKU-1", "qty": 0 },
          "expect_ok": false,
          "expect_error_code": "NEGATIVE_OR_ZERO_QTY"
        },
        {
          "request": { "op": "receive_stock", "warehouse_id": "WH-0", "sku": "SKU-1", "qty": 10 },
          "expect_ok": true,
          "expect_data": { "qty": 10 }
        },
        {
          "request": { "op": "reserve_stock", "warehouse_id": "WH-0", "sku": "SKU-1", "qty": 4 },
          "expect_ok": true,
          "expect_data": { "available": 6 },
          "expect_strict_int_fields": ["available"]
        },
        {
          "request": { "op": "reserve_stock", "warehouse_id": "WH-0", "sku": "SKU-1", "qty": 7 },
          "expect_ok": false,
          "expect_error_code": "INSUFFICIENT_STOCK"
        }
      ]
    }
  ]
}
```

When Task 2 runs, `agenttrial` executes `task_01:create_warehouses_and_reject_duplicate` plus `task_02:reserve_stock_and_updated_qty_error` - and automatically skips the retired `task_01:reject_zero_qty_legacy`.

---

## Step 6: Optional Domain Invariant Hook (`suite/hooks.py`)

If you declared `"invariant_hook": "hooks.py:check_invariants"` in Step 3, create `suite/hooks.py`. The hook runs inside the isolated gate child process (never inside the runner process) after every scenario with `"run_hook": true`.

**Create file:** `suite/hooks.py`

```python
"""Optional domain invariant hook loaded inside the gate child process."""


def check_invariants(system, ctx):
    """Return a list of violation strings (empty list means pass)."""
    # Example: verify an operation or read-only invariant via system.handle(...)
    return []
```

For the full `ctx` fields (including `hook_args`), timeout behavior, and safety rules, see [../adapters/python-subprocess-gate.md §4](../adapters/python-subprocess-gate.md#4-optional-hookspy-signature--safety).

---

## Step 7: Optional Treatment Guides, Reference & Self-Tests (Outside `suite/`)

Keep these files **beside** `suite/` (never inside `suite/`):

- **Treatment guide (`treatments/guide.md`):** Plain UTF-8 Markdown passed via `--context treatments/guide.md` on the guided arm. Keep it general (engineering rules, never hints about specific tasks or expected outputs).
- **Reference solution (`reference/`):** Your own clean implementation of `b2b_retail` to prove your tasks and scenarios are solvable and unambiguous.
- **Suite tests (`tests/`):** Conformance and mutation tests that verify every active scenario passes on `reference/` and fails when you inject targeted bugs. See [`codebase-decay-b2b-retail-py/tests/`](https://github.com/hamednourhani/agenttrial-suites/tree/main/codebase-decay-b2b-retail-py/tests) for a working template.

---

## Complete `b2b-demo/` Layout

After completing Steps 1 to 7, your `b2b-demo/` folder contains:

```text
b2b-demo/
├── suite/                          # Pure runtime Suite Pack (--suite suite)
│   ├── suite.json                  # Required: manifest (Step 3)
│   ├── standing_brief.md           # Optional: public interface contract (Step 2)
│   ├── hooks.py                    # Optional: invariant hook (Step 6)
│   ├── tasks/                      # Required: blind sequential task prompts (Step 4)
│   │   ├── task_01.md
│   │   └── task_02.md
│   └── scenarios/                  # Required: hidden cumulative checks (Step 5)
│       ├── task_01.json
│       └── task_02.json
├── treatments/                     # Optional: --context guides (Step 7)
│   └── guide.md
├── reference/                      # Optional: working solution for self-testing (Step 7)
└── tests/                          # Optional: conformance & mutation tests (Step 7)
```

Only `suite/suite.json`, `suite/tasks/`, and `suite/scenarios/` are strictly required; everything else is optional.

---

## Step 8: Validate & Inspect Before Running Any LLM

From inside `b2b-demo/`, run both commands (free, zero API calls, does not execute `hooks.py`):

```bash
agenttrial validate suite
agenttrial inspect suite --json
```

`validate` verifies `suite/v1`, adapter config schemas, `scenario/v1`, natural sort order, 1:1 pairing between `tasks/` and `scenarios/`, unique scenario IDs, `supersedes` targets in earlier tasks, strict path containment, and `hooks.py` syntax.

Once `validate` passes and your reference implementation passes every scenario (with mutation tests catching broken variants), follow [experiments.md](experiments.md) to run a real A/B comparison.

---

## Related Pages

- Full schema rules and privacy invariants: [../reference/schemas.md](../reference/schemas.md)
- Gate evaluation rules and `hooks.py` signature: [../adapters/python-subprocess-gate.md](../adapters/python-subprocess-gate.md)
- Short checklist for AI assistants: [../agents/authoring-suites.md](../agents/authoring-suites.md)
- Running your validated suite: [experiments.md](experiments.md)
