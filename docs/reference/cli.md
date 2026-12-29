# Command line reference

`agenttrial [--json] <command>` (also `python -m agenttrial.flowio`). `agenttrial --version` prints the version. With `--json` the output is one JSON document. This page is the reference; for a first run read the [quick start](../guides/quickstart.md).

| Command | What it does |
| --- | --- |
| `validate <suite> [--arm A]` | Reads the suite folder and compiles it. Exit 0 valid, 3 with every problem listed. |
| `inspect <suite> [--arm A]` | Prints the plan (the access matrix, environments, networks, what the snapshot tracks). |
| `run --runs-root R --experiment E --arm A [--suite S] [--run-id ID] [--tasks a..b] [--fork-from X] [--yes]` | Creates the experiment from `--suite` (first time), creates the arm from the treatment flags, runs, resumes if the run exists. |
| `status --runs-root R --experiment E` | One line per run: `created`, `running`, `partial` (some tasks done, stopped between tasks), `interrupted` (stopped inside a task), `stalled` (a task hit its round limit), `finished` (every task and phase done). |
| `report --runs-root R --experiment E` | Writes `REPORT.md` for every run: rounds, tokens, cost, regressions per task. |
| `migrate-suite <old-suite> --blueprint B --out O --name N` | Copies a 0.x suite (a folder with `suite.json`) into the flow format. The old folder is untouched. |

Every `--runs-root` is a folder you choose; results never go inside the suite or the repository.

Exit codes: 0 done, 1 unexpected error, 2 bad usage, 3 invalid suite, 4 not found, 5 conflict, 6 stalled (resume), 7 infrastructure (resume or fix the machine). The `outcome` in `--json` is `done`, `stalled`, `infra_error` or `failed`; `done` means the runner reached the end, not that the model's work was good (read the report for that).

`--fork-from` takes `[<experiment>/]<arm>[:<run_id>][@<task_id>]` (run id defaults to `run-01`, task to the last finished one) and needs a new `--run-id`. `--run-id` defaults to `run-01`.

**These treatment flags and the report assume the longitudinal-python blueprint** (a stage named `agent` that reads `MODEL`, `BASE_URL` and the like, and a stage named `gate`). With another flow, write the arm's `treatment.yaml` by hand (see the schemas) and `run` it with `--arm`; everything else works the same.

Treatment flags (frozen when the arm is created): `--agent direct_api|stub`, `--model`, `--base-url`, `--api-key-env`, `--temperature`, `--reasoning-effort`, `--context FILE_OR_DIR` (repeatable), `--stub-script`, `--price-input-uncached`, `--price-input-cached`, `--price-output`, `--description`. Repeating the same flags for an arm that exists is fine (that is how you resume); different flags are an error because a treatment never changes. All three `--price-...` flags are needed for a cost in the report.

Operational limits (may differ between invocations): `--max-rounds` (alias `--max-iters`), `--max-task-tokens`, `--tasks a..b`. A `--tasks` range that is already finished is refused (exit 5).

## What lands on disk

```
<runs-root>/<experiment>/
  provenance.yaml        suite hash and image ids, written last
  snapshot/              frozen copy of the suite
  arms/<arm>/            the frozen treatment
  runs/<arm>/<run>/      state, results, git snapshots, REPORT.md
  workspaces/<arm>/<run>/  the shared workspace stages work in
  code/<arm>/<run>/      clean export of the agent's code
```
