# Adapter: `python_callable` (`SmokeCheck`)

> **Status:** Normative
> **Read this when:** Implementing or testing `src/agenttrial/adapters/python_callable.py`.
> **Source of truth:** Protocol signature in [../reference/contracts.md](../reference/contracts.md).

---

## Config Block (`suite.json` -> `smoke_check`)

Validated against the adapter's registered JSON Schema:
- `type`: `"python_callable"`
- `package_name`: string (Python package directory inside the workspace)
- `target`: `"<module>:<callable>"` (e.g., `"app:create_system"`)
- `expect_method`: optional string (default `"handle"`; verifies the returned object exposes a callable attribute with this name)
- `timeout_seconds`: integer (default `30`)

## Isolation & Env Scrubbing

- Runs in a **fresh child Python subprocess** per check (never imports agent code into the runner process).
- Passes an **allow-listed environment** only (`PATH`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=<workspace>`). Provider API keys and the rest of `os.environ` are never passed.
- Enforces `timeout_seconds` as a hard wall-clock limit.

## Behavior & Error Mapping

1. Syntax-checks all `.py` files under `<workspace>/<package_name>` -> `SmokeResult(passed=False, kind="boot_syntax", ...)`.
2. Imports `<module>` and calls `<callable>()` with no arguments -> `kind="boot_runtime"` on exception.
3. If `expect_method` is set, verifies `callable(getattr(instance, expect_method, None))` -> `kind="missing_method"` if missing or non-callable.
4. Maps subprocess timeout -> `kind="timeout"`; unexpected crash -> `kind="crash"`.
5. All summaries are size-capped and scrubbed through `PathScrubber`. Reveals **zero** scenario details.
