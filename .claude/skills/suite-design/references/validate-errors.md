# `validate` Errors: cause and fix

Read when `agenttrial validate <suite> --json` reports `"valid": false` (exit code `3`). Always fix the cause, never loosen a rule to make validation pass.

Every error code below is verified against `src/agenttrial/core/validator.py` and covered by negative fixtures in `tests/skills/test_suite_design_skill.py`.

| Code | Typical cause | Fix |
| --- | --- | --- |
| `E_SUITE_DIR_MISSING` | The suite path passed to `validate` does not exist or is not a directory | Check the path and ensure it points to the suite directory |
| `E_PATH_ESCAPE` | A manifest path (`suite.json`, `standing_brief`, `tasks.dir`, `gate.scenarios_dir`, `gate.invariant_hook`) or symlink escapes the suite root | Keep every referenced file and symlink target strictly inside the suite directory |
| `E_MISSING_MANIFEST` | `suite.json` is missing from the suite directory | Create `suite.json` matching `schemas/suite/v1.schema.json` |
| `E_SCHEMA_INVALID` | `suite.json` or a scenario JSON file fails JSON parsing, UTF-8 decoding, or its Draft 2020-12 schema (missing required fields, wrong types, unknown keys, invalid adapter config, or `:` in a scenario name) | Check the error message against `schemas/suite/v1.schema.json`, `schemas/scenario/v1.schema.json`, and `agenttrial adapters --json` |
| `E_MISSING_STANDING_BRIEF` | `standing_brief` in `suite.json` points to a file that does not exist | Create the file or set `standing_brief` to `null` |
| `E_MISSING_TASKS_DIR` | `tasks.dir` in `suite.json` does not exist or is not a directory | Create the directory or fix `tasks.dir` |
| `E_INVALID_TASK_ID` | A task markdown filename stem contains characters outside `[A-Za-z0-9_-]` | Rename the file (for example `task_01.md`) |
| `E_NO_TASKS` | `tasks.dir` contains no valid `.md` task files | Add at least one task markdown file with a valid stem |
| `E_MISSING_SCENARIOS_DIR` | `gate.scenarios_dir` does not exist or is not a directory | Create the directory or fix `gate.scenarios_dir` |
| `E_PAIRING_MISMATCH` | A task prompt has no matching `<task_id>.json` scenario file, or a scenario file has no matching `<task_id>.md` prompt | Make task and scenario filename stems match one to one |
| `E_TASK_ID_MISMATCH` | The `task_id` inside a scenario file does not match its filename stem | Set `task_id` equal to the file stem |
| `E_DUPLICATE_SCENARIO_ID` | Two scenarios in the same task share the same `name` | Give every scenario in a task a unique name |
| `E_INVALID_SUPERSEDES` | A `supersedes` entry does not reference an existing `<task_id>:<name>` in a strictly earlier task (typo, same task, or later task) | Point to an existing scenario id in a strictly earlier task under natural sort order |
| `E_HOOK_SPEC` | `gate.invariant_hook` is not in `<rel_path>:<function_name>` format or has an invalid identifier | Use `<rel_path>:<identifier>` (for example `hooks.py:audit_invariants`) |
| `E_HOOK_MISSING` | The file named in `gate.invariant_hook` does not exist | Create the hook file or fix the path |
| `E_HOOK_SYNTAX` | The hook file cannot be read as UTF-8 or fails `ast.parse` (checked without executing) | Fix the encoding or Python syntax error |
| `E_HOOK_FUNC_MISSING` | The function named in `gate.invariant_hook` is not defined at top level of the hook file | Define `def <function_name>(system, ctx):` at module top level |
| `E_UNKNOWN_ADAPTER` | `smoke_check.type`, `gate.type`, or a `metrics[].type` is not registered | Use a type listed by `agenttrial adapters --json` |
| `E_ADAPTER_CONFIG_INVALID` | An adapter config block fails its registered JSON Schema (missing key, wrong type, unknown key) | Fix the config block keys and types for that adapter |
| `E_HOOK_NOT_CONFIGURED` | A scenario sets `run_hook: true`, but `gate.invariant_hook` is `null` or missing | Set `gate.invariant_hook` in `suite.json` or remove `run_hook: true` |
| `E_REPEAT_PLACEHOLDER` | A step contains `{i}` in `request` or `expect_data` without `repeat` set | Add `"repeat": <n>` to the step or replace `{i}` with a literal value |

If an error is not in this table, show the user the exact message, explain it in plain language, and add a row here during the next maintenance pass.
