# Scenario Writing: black-box checks, reference, and mutants

Read at step 3 and step 6. The authoritative semantics (response envelope, fresh instance per scenario, equality rules, `repeat`, `supersedes`, hooks) are in [design a suite](../../../../docs/how-to/design-a-suite.md#6-write-the-hidden-checks); a full example is `examples/python-dev-one-gate/files/checks/scenarios/task_02.json` in the agenttrial-blueprints repository. Read both before writing files. This page adds the practical workflow and patterns.

## 1. Patterns for each task

Write scenarios that call the public `handle(request)` entry point and check only the response.

| Pattern | What it checks |
| --- | --- |
| Happy path | The new operation works and returns the expected `data` |
| Validation error | Bad input returns `ok: false` with the exact `error.code` |
| Boundary | Zero, maximum, empty, duplicate, unknown id |
| Idempotency | Repeating the same request gives the documented result |
| Cross-task interaction | The new behavior combined with something from an earlier task (this is what catches regressions) |
| Reversal | A later task changes an earlier rule: write new scenarios for the new behavior and list the retired one in `supersedes` |
| Volume | `repeat` generates many similar steps; use sparingly |

Each scenario is independent: it gets a fresh system instance, so it must create the state it needs.

## 2. Pitfalls (these cause most validation and gate surprises)

- **Exact key sets:** a returned dict must have exactly the expected keys; an extra key fails. Say in the brief which keys each response has.
- **Strict scalar types:** `1` is not `1.0` and `True` is not `1`. State numeric types in the brief and use `expect_strict_int_fields` where integer-ness matters.
- **Determinism:** no wall-clock values, random ids, or network. Fix dates and ids in the requests.
- **`max_duration_ms`** is a wall-clock budget measured in the gate; use it only for a deliberate scale task, with a generous margin, since machine load changes timing.
- **Scenario names** must not contain `:`; ids are `{task_id}:{name}` and must be unique.
- **`supersedes`** must point at an existing scenario in a strictly earlier task (a scenario field, not a file field). A typo makes the gate report a problem, not a silent no-op.
- **Hooks** (`run_hook`, optional `hooks.py`, set `INVARIANT_HOOK` in `stages/gate.yaml`) are for cross-cutting invariants that plain request and response checks cannot express (for example, totals that must always balance). Prefer plain scenarios; keep to one hook per suite.

## 3. Reference implementation and mutants (the quality gate)

The goal is to show that the scenarios (a) are satisfiable, in order, and (b) catch real defects. Use only the `stub` arm (a stub script, no model).

1. **Reference.** For each task, write the code that satisfies the contract so far. Put each task's files in a stub script (format: `{"schema_version": "1", "tasks": [{"task_id": ..., "files": {path: text}}]}`; example: `templates/suite/treatments/stub/stub/script.json`). Later tasks overwrite or extend files.
2. **Run it as an arm.** Run: `agenttrial build --runs-root <scratch-dir> --experiment <ref-id> --suite <suite> --blueprint <blueprint-folder>`, then `agenttrial run --runs-root <scratch-dir> --experiment <ref-id> --arm reference --treatment <reference-arm-folder> --max-tries 1 --yes` (the arm folder is a copy of `templates/suite/treatments/stub/` with your script). Every task must pass, and cumulative scenarios from earlier tasks must still pass. A failure means a scenario is wrong, the order is wrong, or the reference is wrong; find out which, do not loosen the scenario to match.
3. **Mutants.** For each important rule, copy the reference script and break that rule (wrong error code, skipped validation, off-by-one, state not updated). Run each as its own arm with `--max-tries 1` (and a separate experiment id per mutant, or separate arm names). The run must **stop at the task that owns the rule**. A mutant that still passes means the scenarios are too weak: add or tighten one.
4. **Keep the scripts** (reference and mutants) with the suite, outside the files the agent will ever see; they are authoring assets, not part of the snapshot.

Report the result to the user as a small table: rule, mutant, expected failing task, actual.

## 4. Fix loop for `validate`

Run: `agenttrial validate <suite> --blueprint <blueprint-folder>`. Each reported problem has a code with a row in `validate-errors.md`. Fix the cause, never the symptom, then re-run until the result is valid. Then Run: `agenttrial inspect <suite>` and confirm the task order and the access matrix match the plan from step 3.

## 5. Before declaring the suite done

- Every task has at least two scenarios, and at least one touches earlier behavior.
- Every error code in the brief appears in at least one scenario.
- Reference passes; every planned mutant fails where intended.
- The brief and task prompts contain no hint about future tasks and no architecture advice.
