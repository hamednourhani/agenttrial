# `adapters/` rules (adds to the root `AGENTS.md`)

- Import only `agenttrial.contracts` and third-party packages from `tests/allowed_deps.txt`. Never import `core`, `report`, `cli`, or another adapter (INV-02, `import-linter` independence contract).
- Register new adapters only in the composition root (`cli.py`), and stop and ask before adding one.
- New telemetry goes under your adapter's key in `extensions` (for example `extensions["direct_api"]`), not into core types (INV-03).
- Every adapter passes the shared contract tests in `tests/contracts/`. Update `docs/adapters/<name>.md` in the same PR (INV-13).
- Agent-written code runs only in child processes with an allow-listed environment, never with provider API keys.
