# `src/agenttrial/flow/` rules (adds to the root `AGENTS.md`)

The flow runner core. Standard library only; it never imports `flowio/` or anything else of agenttrial.

- No stage, adapter, provider, container engine or language names here, and no stage purpose either (INV-03, ADR-0023). The runner knows stage names and folders only from the compiled flow.
- The runner is blind (INV-03, ADR-0023): of a result it reads `status` and `summary`; `details` and `usage` are stage-owned and never opened. A stage's `run` block is only handed to its environment. The names the core may read are listed in `contract.py` and `CORE_KEYS` in `tests/flow/test_flow_blindness.py`; adding one needs a reason and a reviewed change. The runner has no token, cost, key or network knowledge.
- Every problem is a named code in `CHECKS`, `PREFLIGHT_CHECKS` or `RUNTIME_CHECKS`, raised in the source and asserted by a test (INV-10). A new code needs both.
- A new module needs a layer in `LAYERS` (`tests/flow/test_flow_architecture.py`); layers only point downwards. Modules stay under the size limits in that file.
- A new environment goes in `flowio/` if it touches the outside world; here only the `Environment` contract and the `host` implementation (with `process.py`, the shared reading of a process-style `run` block) live. Test doubles live in `tests/`.
