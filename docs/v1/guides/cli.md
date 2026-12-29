# Flow runner commands

`python -m agenttrial.flowio [--json] <command>`. With `--json` the output is one JSON document.

| Command | What it does |
| --- | --- |
| `validate <suite> [--arm A]` | Reads the suite folder and compiles it. Exit 0 valid, 3 with every problem listed. |
| `inspect <suite> [--arm A]` | Prints the plan (the access matrix, environments, networks, what the snapshot tracks). |
| `run --runs-root R --experiment E --arm A [--suite S] [--run-id ID] [--tasks a..b] [--fork-from X] [--yes]` | Creates the experiment from `--suite` (first time), creates the arm from the treatment flags, runs, resumes if the run exists. |
| `status --runs-root R --experiment E` | One line per run: `running`, `stalled`, `interrupted`, `done`. |
| `report --runs-root R --experiment E` | Writes `REPORT.md` for every run: rounds, tokens, cost, regressions per task. |
| `migrate-suite <old-suite> --blueprint B --out O --name N` | Copies a 0.7.0 suite into the flow format. The old folder is untouched. |

Treatment flags (frozen when the arm is created): `--agent direct_api|stub`, `--model`, `--base-url`, `--api-key-env`, `--temperature`, `--reasoning-effort`, `--context FILE_OR_DIR` (repeatable), `--stub-script`, `--price-input-uncached`, `--price-input-cached`, `--price-output`, `--description`. Giving them for an arm that exists is an error: a treatment never changes.

Operational limits (may differ between invocations): `--max-iters`, `--max-task-tokens`, `--tasks`.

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
