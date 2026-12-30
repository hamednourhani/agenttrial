# Run-Time Commands: what to use when

Read at steps 1 to 5. This is a decision cookbook. Exact flags, defaults, `--json` shapes, and exit codes are in [docs/reference/cli.md](../../../../docs/reference/cli.md); `agenttrial run --help` is always the final word. Every `build`, `run`, `status` and `report` command takes `--runs-root <dir>` and `--experiment <id>`; use the same root for every command of an experiment. **Build the experiment once, before any `run`:** `build` checks, freezes and builds the images for every arm. `run` then runs one arm; an arm's first run freezes its folder.

Output rules: results and `--json` go to stdout; progress, warnings, and errors go to stderr. Before a run the runner prints the plan (who may read and write what) and asks for confirmation; `--yes` accepts it.

## 1. Read-only commands (no cost, no risk)

| Command | Use it to |
| --- | --- |
| `agenttrial --version` | See which version runs (step 1) |
| `agenttrial validate <suite> --blueprint <blueprint-folder>` | Check a suite against its blueprint before anything is created (step 1) |
| `agenttrial inspect <suite> --blueprint <blueprint-folder>` | Show the plan: access matrix, networks, warnings (step 1) |
| `agenttrial status --runs-root <dir> --experiment <id>` | State per run: `created`, `running`, `partial`, `interrupted`, `stalled`, `finished` |
| `agenttrial report --runs-root <dir> --experiment <id>` | Write `REPORT.md` for every run; safe to repeat |

## 2. Build the experiment once

`build` takes the suite and the **root folder of the blueprint** the suite names (yours, or one from the blueprints catalog). It reads both, checks them together (a bad suite creates nothing), freezes a snapshot of both, builds the images of every stage and checks this machine. It prints each step, what passed and what failed, and the next command. Repeating it on the same inputs changes nothing; a different suite or blueprint is refused (exit `5`).

```bash
agenttrial build \
  --runs-root <runs-root> \
  --experiment <id> \
  --suite <suite> \
  --blueprint <blueprint-folder>
```

## 3. Run an arm (the first run freezes it)

An arm is a **folder** with a `treatment.yaml` (what differs in this run) plus the files it brings. The runner has no flag for a model, an endpoint, a key, prices or context: they are values in that folder or names a stage file declares. The arm folder is written by the suite-design skill (or copied from the blueprint's `treatment-templates/`); `name` in it equals the arm name. An arm can turn stages off and change their settings and files; it cannot add a stage. Keys are host variables a stage file lists under `pass_env`; export them in the shell first (never put a value on a command line); `run` checks them for the arm it runs.

```bash
agenttrial run \
  --runs-root <runs-root> \
  --experiment <id> \
  --arm <control> \
  --treatment <control-folder> \
  --yes
agenttrial run \
  --runs-root <runs-root> \
  --experiment <id> \
  --arm <treatment> \
  --treatment <treatment-folder> \
  --yes
```

Optional flags on `run`, ask before adding: `--tasks task_01..task_03` (run a slice), `--max-tries`. `--max-iters` is an alias of `--max-tries`. If the suite ships the arm in its `treatments/<arm>/` folder (the examples ship `stub`), omit `--treatment`. A bad arm folder (exit `2` or `3`), a failed fork or machine check, or a declined plan makes no arm, so a corrected folder can be given.

Use the same model, endpoint, prices and limits as the control (copy the control's folder and change one thing). Only the variable differs.

Offline dry run with the scripted stub arm (no model, no cost, no key; the arm drops the key the stage would take):

```bash
agenttrial build \
  --runs-root <scratch-dir> \
  --experiment <proof-id> \
  --suite <suite> \
  --blueprint <blueprint-folder>
agenttrial run \
  --runs-root <scratch-dir> \
  --experiment <proof-id> \
  --arm reference \
  --treatment <stub-arm-folder> \
  --max-tries 1 \
  --yes
```

## 4. More runs of an arm (replicates)

A new run id of an existing arm. The arm is frozen by its first run; `run` needs nothing else.

```bash
agenttrial run \
  --runs-root <runs-root> \
  --experiment <id> \
  --arm <arm> \
  --run-id run-02 \
  --yes
```

## 5. Resume

Run the same command again. A finished task is never repeated; a stalled task restarts from its start (its old results are kept aside). Raising `--max-tries` is allowed and is a deviation to disclose. A `--tasks` range that is already finished is refused (exit `5`): give the next range or drop `--tasks`.

## 6. Fork

Start a new run from another run's code after a finished task (the new arm is frozen by this run):

```bash
agenttrial run \
  --runs-root <runs-root> \
  --experiment <id> \
  --arm <new-arm> \
  --treatment <folder> \
  --run-id run-02 \
  --fork-from <source-arm>:run-01@task_05 \
  --yes
```

The source may be in another experiment built from the same suite and blueprint: `--fork-from <other-exp>/<arm>:<run>@<task>`.
