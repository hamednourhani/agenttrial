# Command line reference

`agenttrial [--json] <command>` (also `python -m agenttrial.flowio`). `agenttrial --version` prints the version. With `--json` the output is one JSON document. This page is the reference; for a first run read the [quick start](../guides/quickstart.md).

| Command | What it does |
| --- | --- |
| `validate <suite> [--arm A]` | Reads the suite folder and compiles it. Exit 0 valid, 3 with every problem listed. |
| `inspect <suite> [--arm A]` | Prints the plan (the access matrix, environments, networks, what the snapshot tracks). |
| `run --runs-root R --experiment E --arm A [--suite S] [--treatment DIR] [--run-id ID] [--tasks a..b] [--fork-from X] [--yes]` | Creates the experiment from `--suite` (first time), creates the arm from `--treatment` (a folder) or from the suite's `treatments/<arm>/`, runs, resumes if the run exists. |
| `status --runs-root R --experiment E` | One line per run: `created`, `running`, `partial` (some tasks done, stopped between tasks), `interrupted` (stopped inside a task), `stalled` (a task hit its round limit), `finished` (every task and phase done). |
| `report --runs-root R --experiment E` | Writes `REPORT.md` for every run: per unit, the rounds, how the loop's deciding stage ended, tokens and cost as the stages reported them. |

Every `--runs-root` is a folder you choose; results never go inside the suite or the repository.

Exit codes: 0 done, 1 unexpected error, 2 bad usage, 3 invalid suite, 4 not found, 5 conflict, 6 stalled (resume), 7 infrastructure (resume or fix the machine). The `outcome` in `--json` is `done`, `stalled`, `infra_error` or `failed`; `done` means the runner reached the end, not that the model's work was good (read the report for that).

`--fork-from` takes `[<experiment>/]<arm>[:<run_id>][@<task_id>]` (run id defaults to `run-01`, task to the last finished one) and needs a new `--run-id`. `--run-id` defaults to `run-01`.

**The runner is blind.** It knows stages only as the flow names them, and it has no flag that changes a stage: no model, endpoint, key, price, context or stub flags exist. What differs between arms is a treatment folder (`treatment.yaml` plus the files it brings, frozen with the arm); what a stage is and reads is in its own stage file. A secret is never a value on the command line: a stage's `run.pass_env` lists the host variables it takes, and its environment passes those, by the same names, from your shell. The `run` block is the environment's: the runner never opens it, and a treatment changes it by a deep merge (so the stub arm sets `pass_env: []` and needs no key). The report is built from `record.jsonl` and uses the stage that ends each loop (`decides` in the flow). Converting a 0.x suite is a script in the blueprint, not a command.

`--treatment DIR` names the arm's folder (it must hold `treatment.yaml` whose `name` equals `--arm`). Repeating the same folder for an arm that exists is fine (that is how you resume); a different one is an error because a treatment never changes. Without `--treatment`, the arm is taken from the suite's `treatments/<arm>/`.

Operational limits (may differ between invocations): `--max-rounds` (alias `--max-iters`), `--tasks a..b`. A `--tasks` range that is already finished is refused (exit 5).

## What lands on disk

```
<runs-root>/<experiment>/
  provenance.yaml        suite hash and image ids, written last
  snapshot/              frozen copy of the suite
  arms/<arm>/            the frozen treatment
  runs/<arm>/<run>/      state, results, git snapshots, REPORT.md
  workspaces/<arm>/<run>/  the shared workspace stages work in
  code/<arm>/<run>/      clean export of the code the stages wrote
```
