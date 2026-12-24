# `validate` Errors: cause and fix

Read when `agenttrial validate <suite> --json` reports `"valid": false`.

> **Status of this table:** drafted from the documented validation rules (cli.md, schemas.md, gate spec), **before** the validator exists. The exact wording of real error messages is not yet known. After implementation, regenerate it from the real validator (see "Maintaining this skill" in `SKILL.md`, step 3): produce each error with a small negative fixture and copy the real wording.

Validation exits `3` for these failures. Always fix the cause, never loosen a rule to make validation pass.

| Rule | Typical cause | Fix |
| --- | --- | --- |
| `suite.json` fails `suite/v1` | Missing `schema_version`, `suite_id`, `tasks`, `smoke_check`, or `gate`; misspelled key | Compare with the example in `docs/reference/schemas.md` section 3 |
| Treatment field in `suite.json` | A `model`, `context`, `guides`, or cap was added | Remove it. Treatments are supplied at run time, never in the suite |
| Unknown adapter `type` | `type` names an adapter that is not registered | Use a type listed by `agenttrial adapters --json` |
| Adapter config invalid | `package_name`, `target`, `timeout_seconds`, or `scenarios_dir` missing or wrong type | See the config block of the adapter spec (smoke or gate) |
| Path escapes the suite | `../` or a symlink pointing outside the suite directory | Keep every referenced file inside the suite directory |
| Referenced file missing | `standing_brief`, `tasks.dir`, `scenarios_dir`, or the hook file does not exist | Create it or fix the path |
| Task and scenario files do not pair | `tasks/task_03.md` has no `scenarios/task_03.json`, or the reverse | Make stems match one to one |
| Invalid task id | Filename stem has characters outside letters, digits, `_`, `-` | Rename the file |
| Order looks wrong | `task_10` listed before `task_2` | Order is natural sort; use the same zero-padded width (`task_01` ... `task_10`) |
| `scenario/v1` invalid | Missing `schema_version`, `task_id`, or `scenarios`; unknown key at scenario or step level | Allowed keys are listed in `docs/reference/schemas.md` section 4 |
| `task_id` differs from filename | The `task_id` inside a scenario file does not match its file stem | Make them equal |
| Duplicate scenario id | Two scenarios named the same in one task | Rename one |
| `:` in a scenario name | Name contains a colon | Remove it; ids are `{task_id}:{name}` |
| `supersedes` target invalid | Target does not exist, is in the same or a later task, or has a typo | Point to an existing scenario id in a strictly earlier task |
| `repeat` or `{i}` misuse | `repeat` is not an integer, or `{i}` expected to start at 1 | `{i}` is 0-based: `0 .. repeat-1` |
| `hook_args` without hook | `hook_args` set but `run_hook` is not `true` | Set `run_hook: true` or remove `hook_args` |
| Hook file or function missing | `invariant_hook` names a function that is not defined | Check the `hooks.py:<function>` name |
| `hooks.py` syntax error | Python syntax problem (checked without running the file) | Fix the syntax |
| Empty scenario set | A task has a scenario file with no scenarios | A task needs at least one scenario (an empty active set fails) |

If an error is not in this table, show the user the exact message and the rule it refers to in the docs, explain it in plain language, and (after the fix) add a row here during the next maintenance pass.
