# `core/` rules (adds to the root `AGENTS.md`)

- Import only the standard library and `agenttrial.contracts` (INV-02, `import-linter`).
- No adapter names (`direct_api`, `stub`, `local_git`, `python_*`), provider or transport details (URLs, API keys, model settings), or language-specific parsing here (INV-03). Known leaks are listed in `docs/design/0003-agent-context-and-governance.md`; do not add more. Put such things in the adapter, its config, adapter capabilities, or namespaced `extensions`.
- Every caught error maps to a typed outcome plus a log line (INV-10). Everything written to disk goes through `PathScrubber` (INV-08).
- The agent must never see scenarios, hooks, or future tasks (INV-07).
- Keep functions small. Do not grow `ExperimentEngine.run`; add a stage or helper instead.
