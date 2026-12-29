# `src/agenttrial/flow/` rules (adds to the root `AGENTS.md`)

The flow runner core. Standard library only; it never imports `flowio/` or anything else of agenttrial.

- No stage, adapter, provider, container engine or language names here, and no stage purpose either (INV-03, ADR-0023). The runner knows stage names and folders only from the compiled flow.
- The runner is blind (INV-04): it reads the status of the `decides` stage and nothing else about a result.
- Every problem is a named code in `CHECKS`, `PREFLIGHT_CHECKS` or `RUNTIME_CHECKS`, raised in the source and asserted by a test (INV-10). A new code needs both.
- A new module needs a layer in `LAYERS` (`tests/flow/test_flow_architecture.py`); layers only point downwards. Modules stay under the size limits in that file.
- A new environment goes in `flowio/` if it touches the outside world; here only the `Environment` contract and the `host` and `stub` implementations live.
