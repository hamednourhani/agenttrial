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
- `timeout_seconds`: integer (default `30`)

## Isolation & Env Scrubbing

- Runs in a **fresh child Python subprocess** per check (never imports agent code into the runner process).
- Passes an **allow-listed environment** only:
  - `PATH`
  - `PYTHONDONTWRITEBYTECODE=1`
  - `PYTHONPATH=<workspace>`
- Provider API keys and the rest of `os.environ` are never passed to the child.
- Enforces `timeout_seconds` as a hard wall-clock limit.

## Behavior & Error Mapping

1. Syntax-checks all `.py` files under `<workspace>/<package_name>`. On failure -> `SmokeResult(passed=False, kind="boot_syntax", ...)`.
2. Imports `<module>` and calls `<callable>()` with no arguments. On exception -> `SmokeResult(passed=False, kind="boot_runtime", ...)`.
3. Maps subprocess timeout -> `kind="timeout"`; unexpected crash/empty stdout -> `kind="crash"`.
4. All error summaries are size-capped and scrubbed through `PathScrubber` before entering logs or smoke-fix feedback.
5. Reveals **zero** scenario names, expectations, or test details.
