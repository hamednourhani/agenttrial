# Adapter: `python_subprocess` (`Gate`)

> **Status:** Normative
> **Read this when:** Implementing `src/agenttrial/adapters/python_subprocess.py`, authoring `scenario/v1` files, or writing `hooks.py`.
> **Source of truth:** Protocol signature in [../reference/contracts.md](../reference/contracts.md); schema registration in [../reference/schemas.md](../reference/schemas.md).

---

## 1. Config Block (`suite.json` -> `gate`)

Validated against the adapter's registered JSON Schema:
- `type`: `"python_subprocess"`
- `package_name`: string
- `target`: `"<module>:<callable>"`
- `scenarios_dir`: relative path inside Suite Pack (e.g., `"scenarios"`)
- `timeout_seconds`: integer (default `30`)
- `invariant_hook`: optional `"hooks.py:<function_name>"` (or `null`)

## 2. Subprocess Isolation & Env Scrubbing

- Every gate evaluation runs in a **fresh child Python subprocess** (never imports agent-written code into the runner process).
- Prevents hangs (hard `timeout_seconds`), `sys.exit()` crashes, stale `sys.modules` caching across iterations, and environment/API-key leakage.
- Child receives an **allow-listed environment** only:
  - `PATH`
  - `PYTHONDONTWRITEBYTECODE=1`
  - `PYTHONPATH=<workspace>`
- `hooks.py` (when configured) is loaded via synthetic module isolation **inside the child process**, never inside the runner process.
- Timeout, crash, or empty/unparseable stdout maps to typed `Failure(kind="timeout" | "crash", ...)` entries without crashing the runner.

## 3. `scenario/v1` Evaluation Rules

Each scenario file defines `{schema_version: "1", task_id, scenarios: [...]}`:

- **Scenario ID:** `"{task_id}:{name}"`. `name` MUST NOT contain `:`.
- **Cumulative active set:** Load scenarios for all tasks up to and including the current `task_id` (natural sort order). Remove any scenario ID listed in a later task's `supersedes` array.
- **`supersedes` validation (`agenttrial validate`):** Every entry MUST reference an existing scenario ID from a strictly **earlier** task. Duplicate scenario IDs fail validation.
- **Empty active set fails:** `passed` requires `active_total > 0` AND zero failures.
- **Boot/import failure:** If importing or calling `target()` fails, all active scenarios count as failed (`boot_syntax` or `boot_runtime`) so `active_total` remains accurate.
- **Strict type equality:** Values compare with exact Python types (`type(actual) is type(expected)`): `True != 1` and `1.0 != 1`. Dict comparisons require **exact key sets** (missing or extra keys both fail).
- **`repeat: n`:** Expands a step `n` times, substituting `{i}` in string fields (`1..n`).
- **`max_duration_ms` (optional):** Measured inside the gate child process. Breaches record `Failure(kind="perf_budget", step_index=-2, ...)`, keeping timing budgets visibly distinct from behavioral failures.
- **Step expectations:** Each step checks `expect_ok` plus optional `expect_data`, `expect_error_code`, and `expect_strict_int_fields`. Mismatches produce `Failure(kind="step_mismatch" | "raised" | "bad_response", ...)`.

## 4. Optional `hooks.py` Signature & Safety

Phase 1 supports at most **1 hook per suite**:

```python
@dataclass(frozen=True)
class HookContext:
    task_id: str
    scenario_name: str
    scenario: Mapping[str, Any]   # Read-only raw scenario dict (carries suite-specific flags)

def audit_invariants(system: Any, ctx: HookContext) -> list[dict[str, Any]]:
    ...  # Return [] when valid, or a list of violation dicts
```

- Called **inside the gate child process** after all steps of a scenario pass, unless the scenario sets `"skip_hook": true`.
- Suite-specific flags (e.g., skipping a particular invariant on one scenario) pass through `ctx.scenario` so core and `scenario/v1` stay generic.
- Returning a non-empty list, returning a non-list, or raising an exception marks that scenario failed as `Failure(kind="invariant", step_index=-1, ...)` and **never** crashes the gate or runner.
