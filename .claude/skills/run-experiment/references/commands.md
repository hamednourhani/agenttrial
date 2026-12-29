# Run-Time Commands: what to use when

Read at steps 1 to 5. This is a decision cookbook. Exact flags, defaults, `--json` shapes, and exit codes are in [docs/reference/cli.md](../../../../docs/reference/cli.md); `agenttrial run --help` is always the final word. Every run command takes `--runs-root <dir>` and `--experiment <id>`; use the same root for every command of an experiment. The first command of an experiment also gets `--suite <suite>`.

Output rules: results and `--json` go to stdout; progress, warnings, and errors go to stderr. Before a run the runner prints the plan (who may read and write what) and asks for confirmation; `--yes` accepts it.

## 1. Read-only commands (no cost, no risk)

| Command | Use it to |
| --- | --- |
| `agenttrial --version` | See which version runs (step 1) |
| `agenttrial validate <suite>` | Check a suite before spending money (step 1) |
| `agenttrial inspect <suite>` | Show the plan: access matrix, networks, warnings (step 1) |
| `agenttrial status --runs-root <dir> --experiment <id>` | State per run: `created`, `running`, `partial`, `interrupted`, `stalled`, `finished` |
| `agenttrial report --runs-root <dir> --experiment <id>` | Write `REPORT.md` for every run; safe to repeat |

## 2. Create the first arm (freezes the suite)

An arm is a **folder** with a `treatment.yaml` (what differs in this run) plus the files it brings. The runner has no flag for a model, an endpoint, a key, prices or context: they are values in that folder or names a stage file declares. The arm folder is written by the suite-design skill (or copied from the blueprint's `treatment-templates/`); `name` in it equals the arm name.

Passing `--suite` creates the experiment: the suite is compiled first (a bad suite creates nothing), image tags are resolved to ids, and the suite is frozen. It exits `5` if the experiment already holds a different suite. Keys are host variables a stage file lists under `pass_env`; export them in the shell first (never put a value on a command line).

```bash
agenttrial run --runs-root <runs-root> --experiment <id> --suite <suite> --arm <control> --treatment <control-folder> --yes
```

Optional flags, ask before adding: `--tasks task_01..task_03` (run a slice), `--max-rounds`, `--max-task-tokens`. `--max-iters` is an alias of `--max-rounds`. If the suite ships the arm in its `treatments/<arm>/` folder (the example ships `stub`), omit `--treatment`.

Offline dry run with the scripted stub arm (no model, no cost). The stage may still list a key variable, so set any value:

```bash
AGENT_API_KEY=unused agenttrial run --runs-root <scratch-dir> --experiment <proof-id> --suite <suite> --arm reference --treatment <stub-arm-folder> --max-rounds 1 --yes
```

## 3. Add another arm

Omit `--suite`. Give the new arm its folder.

```bash
agenttrial run --runs-root <runs-root> --experiment <id> --arm <treatment> --treatment <treatment-folder> --yes
```

A context guide is a file in the arm folder that `treatment.yaml` places in the workspace (`files:`). Use the same model, endpoint, prices and limits as the control (copy the control's folder and change one thing). Only the variable differs.

## 4. More runs of an arm (replicates)

A new run id of an existing arm. The arm is frozen; repeat the same `--treatment` folder or omit it (a different folder is refused, exit `2`).

```bash
agenttrial run --runs-root <runs-root> --experiment <id> --arm <arm> --run-id run-02 --yes
```

## 5. Resume

Run the same command again. A finished task is never repeated; a stalled task restarts from its start (its old results are kept aside). Raising `--max-rounds` or `--max-task-tokens` is allowed and is a deviation to disclose. A `--tasks` range that is already finished is refused (exit `5`): give the next range or drop `--tasks`.

## 6. Fork

Start a new run from another run's code after a finished task:

```bash
agenttrial run --runs-root <runs-root> --experiment <id> --arm <new-arm> --treatment <folder> --run-id run-02 --fork-from <source-arm>:run-01@task_05 --yes
```

The source may be in another experiment: `--fork-from <other-exp>/<arm>:<run>@<task>`.
