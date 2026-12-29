# Quick start

Goal: run one experiment in about ten minutes. Free first, then with a model.

You need Python 3.11+, [uv](https://docs.astral.sh/uv/), Docker, and a clone of this repository.

How this works, in four steps: **install** `agenttrial`; **pick a blueprint** (a flow with its stage programs and Dockerfiles; this repository ships `longitudinal-python`, and you can write your own); **build its images**; **run**. The `agenttrial` command itself knows no blueprint and no stage, so `blueprints/` and `docker/` are not part of the installed package: a clone is how you get ours. A run whose image is missing stops before it starts and tells you how to get it.

## 1. Install and build the images once

```bash
uv sync
docker/build.sh          # builds the two stage images and prints their ids
```

## 2. Look at a suite

`examples/minimal` is a tiny suite: two Python tasks, hidden checks, and a ready-made `stub` arm that replays a script instead of calling a model.

```bash
uv run agenttrial validate examples/minimal   # "valid", or every problem listed
uv run agenttrial inspect examples/minimal    # the plan: who may read and write what
```

The plan is the important part. In this suite the stage that writes the code can read the task and the brief but **not** the checks; the stage that judges can read the checks. That is how the checks stay hidden. The runner knows nothing about those roles: it enforces the lists in the flow.

## 3. Run it for free with the stub arm

An **arm** is a folder with a `treatment.yaml`: what differs in this run. The suite ships one, `examples/minimal/treatments/stub/`, which makes the code stage replay a script, so the run costs nothing.

```bash
export AGENT_API_KEY=unused      # the blueprint's code stage declares a key; the stub ignores it
uv run agenttrial run --runs-root ~/runs --experiment try-01 \
  --suite examples/minimal --arm stub --yes
```

The plan is printed first. Without `--yes` you are asked to confirm it. The run ends with `done: 2 task(s) finished`.

## 4. Run with a model

Make an arm: copy the blueprint's template and fill in the model and the endpoint.

```bash
cp -r blueprints/longitudinal-python/treatment-templates/model arms/control
# edit arms/control/treatment.yaml: set `name: control`, MODEL, BASE_URL (and the optional PRICE_* values)
export AGENT_API_KEY="$MY_KEY"   # the stage reads this name; the value stays in your shell
uv run agenttrial run --runs-root ~/runs --experiment exp-01 \
  --suite examples/minimal --arm control --treatment arms/control \
  --tasks task_01..task_01 --yes
```

`--tasks task_01..task_01` runs one task: a cheap first look. A cost appears in the report only if the treatment sets all three `PRICE_*` values; otherwise it shows `n/a`.

**Resume:** if a run stops (exit 6 or 7) or you used `--tasks`, run the same command again. Repeating the same `--treatment` folder is fine; a changed one is refused (use a new `--arm`). A finished `--tasks` range is refused so nothing is paid for twice; give the next range or drop `--tasks`.

## 5. Look at the result

```bash
uv run agenttrial status --runs-root ~/runs --experiment exp-01
uv run agenttrial report --runs-root ~/runs --experiment exp-01
```

`report` writes `REPORT.md` for every run (rounds, how the deciding stage ended, tokens and cost per task). The code the run produced is in `~/runs/exp-01/code/<arm>/<run>/`. "done" means the runner finished, not that the work was good: read the report.

## 6. Make your own suite

Copy `examples/minimal`, then change four things: the tasks (`tasks/`), the hidden checks (`files/checks/scenarios/`), the brief (`prompts/standing_brief.md`), and the package name in the stage files that check it (`PACKAGE` and `TARGET` in `stages/smoke.yaml` and `stages/gate.yaml` of this blueprint). The [suite authoring guide](suite-authoring.md) walks through it. You can also ask an AI assistant: the `suite-design` skill in `.claude/skills/` does it for you, starting from the blueprint.

Have a 0.x suite (a folder with `suite.json`)? The blueprint has a script for it: `uv run python blueprints/longitudinal-python/tools/migrate_0x_suite.py <old-suite> --out <new-folder> --name <name>` copies it into the new format and leaves the old folder untouched.

## Exit codes

0 done, 1 unexpected error, 2 bad usage, 3 invalid suite, 4 not found, 5 conflict (exists, locked, changed, finished range, or a run from the 0.x line), 6 a task stalled (resume it), 7 infrastructure (a stage failed, or Docker, git or an image is missing).

## Advanced options

- **Compare setups:** a second arm folder in the same experiment (for example the first one plus a context guide listed under `files:`); arms never share a workspace. See [running experiments](experiments.md).
- **Fork:** `--fork-from other-arm:run-01@task_05 --run-id run-02` starts from another run's code after `task_05`; `--fork-from other-experiment/arm:run-01@task_05` takes it from another experiment.
- **Limits:** `--max-rounds` (rounds per task; `--max-iters` still works) and `--max-task-tokens`.
- **Your own flow, stages or language:** edit the files of the blueprint (see its [README](../../blueprints/longitudinal-python/README.md), "What you can change"), or read [the schemas](../../schemas/README.md) and [ADR-0013](../adr/0013-flow-runner-and-stage-model.md).
- **All commands and flags:** [cli.md](../reference/cli.md).
