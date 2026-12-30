# Command reference

Every command, every flag, with an example. New here? Start with the [quick start](../start/quickstart.md); for a task-by-task walk-through see the how-to pages, such as [run an experiment](../how-to/run-an-experiment.md).

```
agenttrial [--json] [--version] <command> ...
```

| Command | In one line |
| --- | --- |
| [`validate`](#validate) | check a suite against a blueprint |
| [`inspect`](#inspect) | show the plan: who may read and write what |
| [`build`](#build) | get an experiment ready, once |
| [`run`](#run) | run an arm, resume it, or fork |
| [`status`](#status) | one line per run |
| [`report`](#report) | write `REPORT.md` for every run |

In a clone, activate the environment first (see [install](../start/install.md)), or put `uv run` in front. `python -m agenttrial.flowio` also works.

## Global flags

| Flag | Meaning |
| --- | --- |
| `--json` | print the result as one JSON document on standard output (put it before the command) |
| `--version` | print the version and exit |

Results and `--json` go to standard output. Progress, warnings and errors go to standard error, so `--json` output can be piped safely.

```bash
agenttrial --json status \
  --runs-root ~/runs \
  --experiment try-01
```

## validate

```
agenttrial validate <suite> --blueprint <folder> [--arm <arm>]
```

Reads the suite folder and the blueprint folder and checks them together. Changes nothing on disk.

| Flag | Meaning |
| --- | --- |
| `<suite>` | the suite folder (the one with `suite.yaml`) |
| `--blueprint` | the blueprint folder (the one with `blueprint.yaml`). It must be the blueprint the suite names. Without it the command stops with `BLUEPRINT_MISSING` (exit 3). |
| `--arm` | also check an arm the suite ships in `treatments/<arm>/` |

```bash
agenttrial validate examples/starter \
  --blueprint blueprints/starter
```

```
valid
```

With a problem, it lists every problem at once, each with a code, and exits with 3:

```
BLUEPRINT_MISMATCH: the suite names the blueprint 'starter' but 'my-blueprint' was given
```

All codes are in [what a run records](observability.md#5-check-codes). With `--json`: `{"ok": true, "problems": []}`.

## inspect

```
agenttrial inspect <suite> --blueprint <folder> [--arm <arm>]
```

Prints the plan without running anything. The same flags as `validate`.

```bash
agenttrial inspect examples/starter \
  --blueprint blueprints/starter
```

```
path           agent         gate
checks         -             read
code           write         read
feedback       read          -
...
stage           environment     takes from host
agent           local           -
gate            local           -

snapshot tracks (union of write folders): agent-state, code, feedback/gate
warnings:
  - agent: runs directly on this machine: its folder lists and network are NOT enforced ...
```

- **The table:** which stage may `read` or `write` each workspace folder. Check that the stage doing the work cannot read the hidden checks.
- **takes from host:** the variables (keys) a stage takes from your shell, by name.
- **snapshot tracks:** the folders the runner saves after every step.
- **warnings:** anything you should know first, for example a stage on the host, where nothing is enforced.

## build

```
agenttrial build \
  --suite <suite> \
  --blueprint <folder> \
  --runs-root <folder> \
  --experiment <name>
```

Gets an experiment ready to run. You build an experiment **once**; every arm then runs from it.

| Flag | Meaning |
| --- | --- |
| `--suite` | the suite folder |
| `--blueprint` | the blueprint folder the suite names |
| `--runs-root` | a folder of your choice for all results; never inside the suite or this repository |
| `--experiment` | the experiment's name; it becomes `<runs-root>/<name>/` |

It runs five steps, in order, and prints one line per step:

| Step | What it does |
| --- | --- |
| `read` | reads the suite and the blueprint |
| `check` | checks them together (like `validate`) |
| `freeze` | copies both into `<runs-root>/<experiment>/snapshot/` and freezes them |
| `prepare` | prepares every stage's environment: a container builds its image |
| `machine` | checks this machine: container engine, images, git (keys are checked later, by `run`) |

```bash
agenttrial build \
  --suite examples/starter \
  --blueprint blueprints/starter \
  --runs-root ~/runs \
  --experiment try-01
```

```
[ok] read the suite and its blueprint: suite 'starter', blueprint 'starter'
[ok] check the suite against its blueprint: 2 tasks, 2 stages
[ok] freeze the snapshot: experiment 'try-01' created
[ok] prepare the environments of every stage: local: runs directly on this machine; nothing to prepare
[ok] check this machine: container engine, images and tools are ready (keys are checked when an arm runs)

built: ready to run.
Next: agenttrial run --runs-root ~/runs --experiment try-01 --arm stub
```

- Nothing is created until `read` and `check` pass. After a failed step, the later ones show `skipped`.
- **Retry:** fix the problem and run the same `build` again. A finished step says `already frozen, unchanged`.
- Building an existing experiment from a **different** suite or blueprint is refused (exit 5).
- With `--json`: `{"built": true, "steps": [...], "next": "agenttrial run ..."}`.

## run

```
agenttrial run \
  --runs-root <folder> \
  --experiment <name> \
  --arm <arm>
               [--treatment <folder>] [--run-id <id>] [--tasks <a>..<b>]
               [--fork-from <source>] [--max-tries <n>] [--yes]
```

Runs one arm of a built experiment, or continues it. It reads only the frozen experiment: it needs neither the suite folder nor the blueprint folder.

| Flag | Meaning | Default |
| --- | --- | --- |
| `--runs-root`, `--experiment` | the experiment, as given to `build` | (required) |
| `--arm` | the arm's name | (required) |
| `--treatment` | the arm's folder (with a `treatment.yaml` whose `name` equals `--arm`). Only needed the first time the arm runs. | the suite's `treatments/<arm>/` |
| `--run-id` | which run of the arm | `run-01` |
| `--tasks` | run only a range of tasks: `task_01..task_03`, or one task, `task_02` (same as `task_02..task_02`). The range must start at the next unfinished task or earlier (otherwise exit 2), must not be backwards (exit 2) and must name known tasks (exit 4); a range that is already finished is refused (exit 5). A range never runs the flow's `finish` steps, even when it ends at the last task: run again without `--tasks` to run them. | all tasks |
| `--fork-from` | start from another run's code: `[<experiment>/]<arm>[:<run_id>][@<task_id>]` ([fork a run](../how-to/fork-a-run.md)) | no fork |
| `--max-tries` | tries for every loop in the flow, for this invocation (`--max-iters` is an old name for it) | each loop's own `max_tries`, or 10. It replaces the limit of every loop, nested ones too: with an inner loop of 4 and an outer loop of 10, `--max-tries 12` allows up to 12 x 12 = 144 agent turns per task |
| `--yes` | do not ask to confirm the plan | ask |

**First run of an arm:**

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment py-01 \
  --arm control \
  --treatment arms/control
```

It checks the arm folder, the fork source (if any) and the machine (keys, images), shows the plan, and asks you to confirm. Then the arm folder is copied into the experiment and frozen. If anything fails before that, no arm is made, so you can fix the problem and try again.

**Every later run of the arm** needs no `--treatment`:

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment py-01 \
  --arm control \
  --yes                 # continue run-01
agenttrial run \
  --runs-root ~/runs \
  --experiment py-01 \
  --arm control \
  --run-id run-02 \
  --yes # a second run
agenttrial run \
  --runs-root ~/runs \
  --experiment py-01 \
  --arm control \
  --tasks task_01..task_02 \
  --yes
```

Rules:

- A frozen arm never changes. Giving the same folder again is fine; a different one is refused (exit 5). Use a new arm name instead.
- A finished task is never run again. A `--tasks` range that is already finished is refused (exit 5).
- `--max-tries` and `--tasks` may differ between invocations; the arm may not.
- `run` on an experiment that was never built is exit 4, and the message gives the `build` command.
- There is no flag for a model, a key, a price, a guide or a stub. All of that is in the arm folder, so it is written down and frozen ([how to compare setups](../how-to/compare-setups.md)).
- A secret is never a value on the command line. A stage lists the variables it takes from your shell (`pass_env`); export them before `run`.

The last line says how it ended: `done: 2 task(s) finished`, or the reason it stopped. With `--json` the `outcome` is `done`, `stalled`, `infra_error` or `failed`.

## status

```
agenttrial status \
  --runs-root <folder> \
  --experiment <name>
```

```bash
agenttrial status \
  --runs-root ~/runs \
  --experiment try-01
```

```
stub:run-01 finished, 2 of 2 tasks done
wrong:run-01 stalled task_01 (loop-1 try 3), 0 of 2 tasks done
```

| State | Meaning |
| --- | --- |
| `created` | no task has started |
| `running` | a process is working on it now |
| `partial` | some tasks are done; it stopped between tasks |
| `interrupted` | it stopped in the middle of a task |
| `stalled` | a task used all its tries |
| `finished` | every task is done |

A stalled, interrupted or running run also names the task it is on and its tries per loop. With `--json`: `{"experiment": ..., "runs": [{"arm", "run_id", "state", "tasks_done", "tasks_total", "task", "tries"}, ...]}` (`task` is null and `tries` empty when the run is not on a task).

## report

```
agenttrial report \
  --runs-root <folder> \
  --experiment <name>
```

Writes `runs/<arm>/<run>/REPORT.md` for every run and prints their paths.

```bash
agenttrial report \
  --runs-root ~/runs \
  --experiment try-01
```

```
runs/stub/run-01/REPORT.md
runs/wrong/run-01/REPORT.md
```

What the columns mean: [read the results](../how-to/read-the-results.md#2-the-report).

## Exit codes

| Code | Meaning | What to do |
| --- | --- | --- |
| `0` | done (or built). The runner reached the end; it says nothing about the quality of the work. | `agenttrial report` |
| `1` | unexpected error | read the message; report a bug |
| `2` | bad usage: a wrong flag, a reversed `--tasks` range, a bad arm folder | fix the command |
| `3` | invalid suite, blueprint or arm; every problem is listed | fix each listed problem ([codes](observability.md#5-check-codes)) |
| `4` | not found, or `run` before `build` | check `--runs-root` and `--experiment`; run `build` |
| `5` | conflict: it exists, it is locked by another process, it changed, the range is finished, or the run is from the 0.x line | read the message; use a new arm for a changed one |
| `6` | a task stalled: no pass within its tries (a stage `error` is exit `7`) | read the last result; run the same command again ([resume](../how-to/resume-a-run.md)) |
| `7` | infrastructure: a stage crashed or timed out, or Docker, git, an image or a key is missing | fix the machine; run the same command again |

## Where things go on disk

```
<runs-root>/<experiment>/
  provenance.yaml          file hashes of the snapshot and the tool version
  snapshot/                the frozen suite, and the blueprint in snapshot/blueprint/
  arms/<arm>/              the frozen arm folders
  runs/<arm>/<run>/        state, results, saved snapshots of the work, REPORT.md
  workspaces/<arm>/<run>/  the folder the stages work in
  code/<arm>/<run>/        a clean copy of the code the stages wrote
```

Every file in detail: [what a run records](observability.md#3-what-lands-on-disk).
