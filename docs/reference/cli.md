# Command line reference

`agenttrial [--json] <command>` (also `python -m agenttrial.flowio`). `agenttrial --version` prints the version. With `--json` the output is one JSON document. This page is the reference; for a first run read the [quick start](../guides/quickstart.md).

| Command | What it does |
| --- | --- |
| `validate <suite> --blueprint B [--arm A]` | Reads the suite folder and the blueprint folder `B` and compiles them together. Exit 0 valid, 3 with every problem listed. |
| `inspect <suite> --blueprint B [--arm A]` | Prints the plan (the access matrix, environments, networks, what the snapshot tracks). |
| `build --suite S --blueprint B --runs-root R --experiment E` | Gets an experiment ready, once, before `run`. Steps, in order: `read` (suite and blueprint), `check` (compile them together), `freeze` (snapshot of both), `prepare` (every environment of every stage: a container builds its image), `machine` (engine, git; keys are checked by `run`, per arm). Prints one line per step, the plan, and the `run` command to use next. |
| `run --runs-root R --experiment E --arm A [--treatment DIR] [--run-id ID] [--tasks a..b] [--fork-from X] [--max-tries N] [--yes]` | Runs an arm of a built experiment, or resumes. The first run of an arm checks its folder (`--treatment DIR`, or the suite's `treatments/<arm>/`) and freezes it when you confirm the plan, after the arm, the fork source and the machine have all been checked; later runs need no folder. It reads only the frozen experiment: it needs neither the suite folder nor the blueprint folder. |
| `status --runs-root R --experiment E` | One line per run: `created`, `running`, `partial` (some tasks done, stopped between tasks), `interrupted` (stopped inside a task), `stalled` (a task hit its try limit), `finished` (every task and phase done). |
| `report --runs-root R --experiment E` | Writes `REPORT.md` for every run: per unit, the tries, how the last stage of the loop ended, tokens and cost as the stages reported them. |

Every `--runs-root` is a folder you choose; results never go inside the suite or the repository.

Exit codes: 0 done (or built), 1 unexpected error, 2 bad usage, 3 invalid suite, blueprint or arm, 4 not found (`run` before `build` is exit 4 and names the build command), 5 conflict, 6 stalled (resume), 7 infrastructure (resume or fix the machine; for `build`, a failed prepare or machine check; for `run`, a missing key or image). The `outcome` in `--json` is `done`, `stalled`, `infra_error` or `failed`; `done` means the runner reached the end, not that the model's work was good (read the report for that).

`--fork-from` takes `[<experiment>/]<arm>[:<run_id>][@<task_id>]` (run id defaults to `run-01`, task to the last finished one) and needs a new `--run-id`. `--run-id` defaults to `run-01`.

**The runner is blind.** It knows stages only as the flow names them, and it has no flag that changes a stage: no model, endpoint, key, price, context or stub flags exist. What differs between arms is a treatment folder (`treatment.yaml` plus the files it brings, frozen with the arm); what a stage is and reads is in its own stage file. A secret is never a value on the command line: a stage's `run.pass_env` lists the host variables it takes, and its environment passes those, by the same names, from your shell. The `run` block is the environment's: the runner never opens it, and a treatment changes it by a deep merge (so the stub arm sets `pass_env: []` and needs no key). The report is built from `record.jsonl` and uses the stage that ends each loop (`decides` in the flow). Converting a 0.x suite is not a command (a migration helper is planned).

`--blueprint B` is the **root folder of one blueprint** (the one that holds `blueprint.yaml`); there is no search path and no environment variable. It must be the blueprint the suite names, or the check says `BLUEPRINT_MISMATCH`.

`run --treatment DIR` names the arm's folder the first time the arm runs (it must hold `treatment.yaml` whose `name` equals `--arm`). Giving the same folder again is fine; a different one for an arm that exists is exit 5, because a frozen arm never changes. Without `--treatment`, the arm is taken from the suite's `treatments/<arm>/`. A bad arm folder (exit 2 or 3), a failed fork source, a missing key or image, or a plan you decline creates no arm, so you can fix the problem and give a different folder. An arm may turn stages off and change their settings, access and files; it cannot add a stage or change the order. Building the same inputs again is fine and changes nothing ("already frozen, unchanged"; that is how you retry after a failed step); a different suite or blueprint for an experiment that exists is exit 5. `build` creates nothing until `read` and `check` pass; after the first failure the later steps are shown as `skipped`. With `--json`, `build` prints `{built, steps, next}`.

Operational limits (may differ between invocations): `--max-tries` (alias `--max-iters`; it replaces the `max_tries` of every loop, and a loop with none of its own gets 10), `--tasks a..b`. A `--tasks` range that is already finished is refused (exit 5).

## What lands on disk

```
<runs-root>/<experiment>/
  provenance.yaml        file hashes of the snapshot and the tool version, written last
  snapshot/              frozen copy of the suite, and of the whole blueprint in snapshot/blueprint/
  arms/<arm>/            the frozen treatment
  runs/<arm>/<run>/      state, results, git snapshots, REPORT.md
  workspaces/<arm>/<run>/  the shared workspace stages work in
  code/<arm>/<run>/      clean export of the code the stages wrote
```
