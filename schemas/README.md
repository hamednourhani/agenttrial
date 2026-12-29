# Schemas

The YAML schemas of every kind the runner reads or writes (ADR-0013 to ADR-0022). Released schemas are frozen: a hash snapshot in `tests/schemas/schema_hashes.json` fails if one changes, and a change means a new version file and an ADR.

| Schema | What it describes |
|---|---|
| `suite` (v2) | tasks, the default flow, files placed in the workspace |
| `flow` (v1) | stage names in three phases; per stage, the folders it may `read` and `write`, and which earlier `results` it receives |
| `stage` (v1) | what to run and where; no access lists; configured only by arguments and env vars; `retry` |
| `environment` (v1), `environment-container` (v1) | where a stage runs; container spec owned by the container component |
| `treatment` (v6) | an arm: per-stage changes, added stages, own files, canaries |
| `stage-result` (v1) | `{status, summary, details?, usage?}` |
| `flow-state` (v1) | what the runner needs to resume |

Examples: `schemas/examples/orders-go/` (a suite with four arms) and `schemas/examples/orders-go-blueprint/` (the blueprint it runs on: a flow, four stages, three environments; it shows the formats, it is not a runnable blueprint) and `schemas/examples/state/state.yaml`. For a suite that runs, see `examples/minimal/`.

Rules in the schemas: paths are relative, with no `..`, no absolute path and no dot-folders (so never `.` or `.git`); `read` and `write` are required on every flow entry (they may be empty); a stage file cannot carry access lists.

Rules checked after loading, when the runner compiles an arm: a stage listed twice, an unknown stage or environment, `results` naming a stage that is not earlier, a read path nothing provides, a write path inside suite data, a host stage without `unenforced`, a treatment adding a stage that already exists. The runner prints the access matrix from the compiled result and waits for confirmation before it runs.
