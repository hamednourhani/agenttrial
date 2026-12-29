# v1 schemas and example (draft, for review)

These are the YAML schemas that match ADR-0013 to ADR-0021. They replace the older drafts in `docs/design/flow-v1/`, which stay as reference.

| Schema | What it describes |
|---|---|
| `suite` (v2) | tasks, the default flow, files placed in the workspace |
| `flow` (v1) | stage names in three phases; per stage, the folders it may `read` and `write`, and which earlier `results` it receives |
| `stage` (v1) | what to run and where; no access lists; configured only by arguments and env vars; `retry` |
| `environment` (v1), `environment-container` (v1) | where a stage runs; container spec owned by the container component |
| `treatment` (v6) | an arm: per-stage changes, added stages, own files, canaries |
| `stage-result` (v1) | `{status, summary, details?, usage?}` |
| `flow-state` (v1) | what the runner needs to resume |

Example: `examples/orders-go/` (suite, flow, four stages, three environments, four arms) and `examples/state/state.yaml`.

Rules in the schemas: paths are relative, with no `..`, no absolute path and no dot-folders (so never `.` or `.git`); `read` and `write` are required on every flow entry (they may be empty); a stage file cannot carry access lists.

Rules checked after loading, when the runner compiles an arm: a stage listed twice, an unknown stage or environment, `results` naming a stage that is not earlier, a read path nothing provides, a write path inside suite data, a host stage without `unenforced`, a treatment adding a stage that already exists. The runner prints the access matrix from the compiled result and waits for confirmation before it runs.
