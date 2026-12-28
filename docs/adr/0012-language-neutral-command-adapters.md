# ADR-0012: Language-Neutral `command` Smoke Check and Gate

- **Status:** Proposed (written by the unattended refactor session; the user accepts it by merging)
- **Date:** 2026-12-28
- **Enforced by:** `tests/contracts/test_command_adapters.py`, `tests/architecture/test_core_ratchets.py`, `test_a_new_language_runs_a_whole_experiment_through_public_contracts`, and the Go and Java engine tests added with the example suites.

## Context
Every shipped smoke check and gate (`python_callable`, `python_subprocess`) imports the agent's code into a Python process. A suite for any other language had no adapter. [RFC-0002](../design/0002-capability-roadmap.md) Pillar D plans polyglot adapters, and the canary adapter (`tests/canary/`) showed the plug points work but ran no real toolchain. The scenario format (`scenario/v1`) is already language-neutral: JSON requests and expectations, no Python.

## Decision
1. **Two generic adapters, not one per language:** a `command` `SmokeCheck` (run a build command, pass on exit `0`) and a `command` `Gate` (start the program, send each scenario request as one JSON line on stdin, read one JSON line from stdout). A suite selects the language only through its `suite.json` commands, for example `go build` or `javac`.
2. **Same behavior as the Python gate:** cumulative active scenarios, `supersedes`, strict comparison, the same failure kinds, a fresh process per scenario, fields capped at 512 bytes.
3. **Build outputs live outside the workspace:** `{out}` expands to a temporary directory, so diff stats, exports and metrics see only source files.
4. **Allow-listed environment:** only toolchain variables reach the build and the program; provider keys never do (INV-08).
5. **No new contract and no schema change:** both adapters implement the existing `SmokeCheck` and `Gate` protocols and publish their config schemas through the existing registry. They are registered in `cli.py` (composition root). `run_hook` and `invariant_hook` stay Python-only and are ignored by the `command` gate.

## Consequences & Trade-Offs
- **Pros:** Go, Java, and any toolchain with a command line work today with no core change; one scenario file format; the engine acceptance suite and corpus are unaffected.
- **Cons:** the program must speak the JSON-lines protocol (the task text says so); there is no container isolation (a build runs on the host, like the Python gate); no invariant hooks for other languages.
- **Risk:** the agent sees build errors in smoke feedback (compiler output), like Python tracebacks today; they never contain scenario details.

## Revisit When
If a language cannot expose a stdin/stdout loop, or isolation becomes necessary, add a container-based adapter with its own ADR rather than extending this one.
