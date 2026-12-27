# `tests/` rules (adds to the root `AGENTS.md`)

- When a check fails, fix the code, not the check. Editing a snapshot (`contract_surface.json`, `schema_hashes.json`) or a baseline (`tests/architecture/baseline.json`: values may only go down, raising one needs an ADR reference), or adding `skip`, `xfail`, `noqa`, or `type: ignore`, needs a justification in the PR description, plus an ADR for snapshots.
- `tests/acceptance/` tests the engine only through the five protocols, using the fakes in `tests/fakekit/` (contract-verified: the contract tests run them too). They import only `agenttrial.contracts`, `core` and `report`, never adapters or private names (`tests/architecture/test_acceptance_isolation.py`). New engine requirements go here first.
- `tests/wiring/` runs the real executable and a loopback fake endpoint (127.0.0.1 only, no network). Keep it thin and offline: wiring bugs only, not behavior that unit or contract tests can cover.
- Every behavior change gets a test in the same PR. Engine tests go through the contracts and public outputs (run-log events, files, exit codes), not internals.
- Never put private terms in a test, not even to test the denylist. Assemble fake values from pieces, as `tests/contracts/test_hygiene_and_denylist.py` does.
