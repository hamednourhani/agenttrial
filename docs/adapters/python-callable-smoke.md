# Adapter: `python_callable` (`SmokeCheck`)

## Overview

`python_callable` is the `SmokeCheck` adapter. After each agent turn it checks, in a throwaway child Python process, that the agent's code at least compiles, imports and boots. It reveals nothing about the hidden scenarios. You care about it when you configure the `smoke_check` block of `suite.json` or want to know what a smoke failure means.

> **Status:** Normative. Implemented in `src/agenttrial/adapters/python_callable.py`. The Protocol signature lives in [../reference/contracts.md](../reference/contracts.md).

## Configuration (`suite.json` -> `smoke_check`)

The block is validated against the adapter's registered JSON Schema:
- `type`: `"python_callable"`
- `package_name`: string (Python package directory inside the workspace)
- `target`: `"<module>:<callable>"` (e.g., `"app:create_system"`)
- `expect_method`: optional string (default `"handle"`; verifies the returned object exposes a callable attribute with this name)
- `timeout_seconds`: integer (default `30`)

## Isolation & env scrubbing

- Runs in a **fresh child Python subprocess** per check (never imports agent code into the runner process).
- Passes an **allow-listed environment** only (`PATH`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=<workspace>`). Provider API keys and the rest of `os.environ` are never passed.
- Enforces `timeout_seconds` as a hard wall-clock limit.

## How it behaves & error mapping

The check runs these steps in order:

1. Syntax-checks all `.py` files under `<workspace>/<package_name>` -> `SmokeResult(passed=False, kind="boot_syntax", ...)`.
2. Imports `<module>` and calls `<callable>()` with no arguments -> `kind="boot_runtime"` on exception.
3. If `expect_method` is set, verifies `callable(getattr(instance, expect_method, None))` -> `kind="missing_method"` if missing or non-callable.
4. Maps subprocess timeout -> `kind="timeout"`; unexpected crash -> `kind="crash"`.
5. All summaries are size-capped and scrubbed through `PathScrubber`. Reveals **zero** scenario details.
