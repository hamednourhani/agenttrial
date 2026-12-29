# `validate` Problems: codes, causes, fixes

Read when `agenttrial validate <suite>` exits `3`. It lists every problem at once, each with a file and a code. Always fix the cause, never loosen a rule to make validation pass. The codes are defined in `src/agenttrial/flow/compile.py`; the same list is in [docs/reference/observability.md](../../../../docs/reference/observability.md#5-check-codes).

| Code | Meaning | Fix |
| --- | --- | --- |
| `SHAPE` | A file does not match its kind (missing `kind`, `version`, `name` or `spec`, a wrong field, a bad path, or two tasks with the same id) | Compare the file with its schema in `schemas/`; give each task a unique id; paths are relative with no `..` |
| `NAME_MISMATCH` | A file's `name` is not the name it is stored under (`stages/gate.yaml` must be named `gate`) | Make the name equal to the file stem |
| `FLOW_UNKNOWN` | The suite's `flow` names a file that is not in `flows/` | Create `flows/<name>.yaml` or fix `spec.flow` in `suite.yaml` |
| `STAGE_UNKNOWN` | The flow lists a stage that has no file in `stages/` | Create the stage file or fix the name in the flow |
| `STAGE_TWICE` | A stage appears twice in the flow | List each stage once |
| `ENV_UNKNOWN` | A stage names an environment that has no file in `environments/` | Create it or fix `environment` in the stage file |
| `FILE_MISSING` | A file the suite or arm brings (`spec.files`, `tasks`, an arm's files) does not exist | Create it or fix the path |
| `DATA_OVERLAP` | Two suite data entries place files at overlapping paths | Give each a separate target folder |
| `READ_UNPROVIDED` | A stage reads a path that no suite data and no earlier stage provides | Provide it in `spec.files`, write it in an earlier stage, or remove it from `read` |
| `WRITE_OVERLAPS_SUITE` | A stage may write into a folder that holds suite data | Write to a different folder; suite data is never edited by a stage |
| `RESULTS_NOT_EARLIER` | A stage asks for the `results` of a stage that is not earlier in the flow | Reorder the flow or drop the entry |
| `ARM_UNKNOWN` | `--arm` names an arm that does not exist | Check the arm name |
| `ARM_STAGE_UNKNOWN` | A treatment changes a stage that is not in the flow | Fix the stage name |
| `ARM_INSERT_POINT` | A treatment adds a stage but its insert point is in another phase or unknown | Insert it before or after a stage of the same phase |
| `ARM_STAGE_EXISTS` | A treatment adds a stage the suite already has | Change the existing stage instead |
| `ARM_STAGE_MISSING` | A treatment adds a stage without its own stage file | Add the stage file in the treatment folder |
| `LOOP_DECIDER` | A loop's `decides` stage is not one of its stages, or is turned off | Name a stage inside the loop and keep it on |

Loader problems come first and name the file: a `.yml` file (use `.yaml`), a duplicate key, an anchor, a symlink, a file that is not UTF-8, invalid YAML. Fix the file named.

If `inspect` or `run` reports a **preflight** problem instead (`REQUIREMENT` for a missing image or engine, or for a variable a stage takes from the host that is not set, `RUN_INVALID` for a `run` block its environment does not accept, `GIT_MISSING`), the suite is valid but the machine is not ready: build the images with `docker/build.sh`, export the key variable, install git.
