# `tests/` rules (adds to the root `AGENTS.md`)

- When a check fails, fix the code, not the check. Editing a snapshot (`tests/schemas/schema_hashes.json`) or a baseline (`tests/architecture/baseline.json`: the list may only shrink, adding one needs an ADR reference), or adding `skip`, `xfail`, `noqa`, or `type: ignore`, needs a justification in the PR description, plus an ADR for snapshots.
- `tests/flow/` tests the runner through the stub and host environments; `tests/flowio/` tests the loader, the CLI and the container environment. Governance tests (imports, layers, size, blindness, check codes) live in `tests/flow/test_flow_architecture.py` and `tests/flowio/test_flowio_architecture.py`.
- The stage programs of the real blueprints are tested in the `agenttrial-blueprints` repository, not here. The starter blueprint is tested end to end through `agenttrial build` and `run` in `tests/flowio/test_flowio_build.py`.
- Every behavior change gets a test in the same PR. Tests go through public outputs (result files, exit codes, the recorded run), not internals.
- Never put private terms in a test, not even to test the denylist. Assemble fake values from pieces, as `tests/repo/test_hygiene_and_denylist.py` does.
