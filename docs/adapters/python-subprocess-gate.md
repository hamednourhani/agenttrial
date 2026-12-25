# Adapter: `python_subprocess` (`Gate`)

## Overview

`python_subprocess` is the `Gate` adapter. It decides whether a task passes by running every active scenario (all scenarios of the current and earlier tasks, minus superseded ones) against the agent's code in a fresh child Python process. It is black-box: only requests and responses are compared. You care about it when you author `scenario/v1` files, write `hooks.py`, or fill in the `gate` block of `suite.json`.

> **Status:** Normative. Implemented in `src/agenttrial/adapters/python_subprocess.py`. The Protocol signature lives in [../reference/contracts.md](../reference/contracts.md); the schema example is in [../reference/schemas.md §4](../reference/schemas.md#4-scenariov1-python_subprocess-gate-input).

## 1. Config Block (`suite.json` -> `gate`)

The block is validated against the adapter's registered JSON Schema:
- `type`: `"python_subprocess"`
- `package_name`: string
- `target`: `"<module>:<callable>"`
- `scenarios_dir`: relative path inside Suite Pack (e.g., `"scenarios"`)
- `timeout_seconds`: integer (default `30`)
- `invariant_hook`: optional `"hooks.py:<function_name>"` (or `null`)

## 2. System Under Test Protocol & Subprocess Isolation

The "system under test" is the object your `target` returns. These rules describe how the gate talks to it and keeps it isolated:

1. **`handle()` protocol:** `target()` returns an object exposing `handle(request: dict) -> {"ok": bool, "data": Any, "error": {"code": str, "message": str}}`. `ok` must be a strict `bool`; failing responses (`ok: false`) must carry an `error` dict with `code`.
2. **Fresh instance per scenario:** `target()` is called **once per scenario**, so scenarios stay independent and order-insensitive. Steps inside one scenario share that single instance.
3. **Fresh child process per evaluation:** Prevents hangs (hard `timeout_seconds`), `sys.exit()` crashes, stale `sys.modules` caching across iterations, and env/API-key leakage.
4. **Allow-listed environment only:** `PATH`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=<workspace>`.
5. **Dedicated result-file verdict channel:** The runner passes a temp result-file path outside `cwd` to the child process. The child writes its JSON verdict to that file; **stdout/stderr are ignored** (except a size-capped tail for crash summaries), so stray `print()` calls in agent code never corrupt gate evaluation.
6. **`hooks.py` runs inside the child process** via synthetic module isolation.
7. Timeout, crash, or missing/invalid result file maps to `Failure(kind="timeout" | "crash", step_index=None, ...)` without crashing the runner.

## 3. `scenario/v1` Evaluation Rules

These rules define how scenarios are selected and how responses are compared:

- **Scenario ID:** `"{task_id}:{name}"`. `name` MUST NOT contain `:`.
- **Cumulative active set:** Load scenarios for all tasks up to and including the current `task_id` (natural sort order), removing IDs listed in any later task's `supersedes` array.
- **`supersedes` validation (`validate`):** Every entry MUST reference an existing scenario ID in a strictly **earlier** task. Duplicate scenario IDs fail validation.
- **Empty active set fails:** `passed` requires `active_total > 0` AND zero failures.
- **Boot/import failure:** If importing or calling `target()` fails, all active scenarios count as failed (`boot_syntax` or `boot_runtime`, `step_index=None`) so `active_total` remains accurate.
- **Strict scalar equality, structural container equality:**
  - Scalars compare with exact Python types (`type(actual) is type(expected)`): `True != 1` and `1.0 != 1`.
  - Dicts compare with `isinstance(..., dict)` and **exact key sets** (missing or extra keys fail).
  - Lists compare with `isinstance(..., list)` and exact length, elementwise.
- **`repeat: n`:** Expands a step `n` times, substituting `{i}` **0-based** (`0..n-1`) in string fields.
- **`max_duration_ms` (optional):** Measured inside the gate child process. Breaches record `Failure(kind="perf_budget", step_index=None, ...)`.
- **Step expectations:** Each step checks `expect_ok` plus optional `expect_data`, `expect_error_code`, and `expect_strict_int_fields`. Mismatches produce `Failure(kind="step_mismatch" | "raised" | "bad_response", step_index=<0-based int>, ...)`.

## 4. Optional `hooks.py` Signature & Safety

A hook is an optional Python function that checks extra invariants after a scenario passes. Phase 1 supports at most **1 hook per suite**, **opt-in per scenario** (`"run_hook": true`):

```python
@dataclass(frozen=True)
class HookContext:
    task_id: str
    scenario_name: str
    hook_args: Mapping[str, Any]    # Read-only copy of scenario.hook_args (default {})

def audit_invariants(system: Any, ctx: HookContext) -> list[dict[str, Any]]:
    ...  # Return [] when valid, or a list of violation dicts
```

- Called **inside the gate child process** after all steps of a scenario pass, **only if** the scenario sets `"run_hook": true`.
- Hook-specific options (e.g., `skip_balance_match`) travel through `ctx.hook_args` so `scenario/v1` stays strict and generic (`additionalProperties: false`).
- Returning a non-empty list, returning a non-list, or raising an exception fails that scenario with `Failure(kind="invariant", step_index=None, ...)` and never crashes the gate or runner.
