# Quick start

Goal: run one experiment in about ten minutes. Free first, then with a model.

You need Python 3.11+, [uv](https://docs.astral.sh/uv/), Docker, and a clone of this repository. Run every command from the repository root (`blueprints/` and `docker/` live in the repository, not in the installed package).

## 1. Install and build the images once

```bash
uv sync
docker/build.sh          # builds the two stage images and prints their ids
```

## 2. Look at a suite

`examples/minimal` is a tiny suite: two Python tasks, hidden checks, and a script for the free stub agent.

```bash
uv run agenttrial validate examples/minimal   # "valid", or every problem listed
uv run agenttrial inspect examples/minimal    # the plan: who may read and write what
```

The plan is the important part. The `agent` stage can read the task and the brief but **not** the checks; the `gate` stage can read the checks. That is how the checks stay hidden.

## 3. Run it for free with the stub agent

The stub agent replays a script instead of calling a model. `examples/minimal/stub_script.json` has one entry per task.

```bash
uv run agenttrial run --runs-root ~/runs --experiment try-01 \
  --suite examples/minimal --arm stub --agent stub \
  --stub-script examples/minimal/stub_script.json --yes
```

The plan is printed first. Without `--yes` you are asked to confirm it. The run ends with `done: 2 task(s) finished`.

## 4. Run with a model

```bash
export MY_KEY=...                      # the key stays in your shell, never on the command line
uv run agenttrial run --runs-root ~/runs --experiment exp-01 \
  --suite examples/minimal --arm control \
  --model my-model --base-url https://api.example.com/v1 --api-key-env MY_KEY \
  --price-input-uncached 0.15 --price-input-cached 0.003 --price-output 0.6 \
  --tasks task_01..task_01 --yes
```

`--tasks task_01..task_01` runs one task: a cheap first look. The three `--price-...` flags are needed for a cost in the report; without all three it shows `n/a`.

**Resume:** if a run stops (exit 6 or 7) or you used `--tasks`, run the same command again. Repeating the same flags is fine; changed flags are refused (use a new `--arm`). A finished `--tasks` range is refused so nothing is paid for twice; give the next range or drop `--tasks`.

## 5. Look at the result

```bash
uv run agenttrial status --runs-root ~/runs --experiment exp-01
uv run agenttrial report --runs-root ~/runs --experiment exp-01
```

`report` writes `REPORT.md` for every run (rounds, tokens, cost, regressions per task). The agent's code is in `~/runs/exp-01/code/<arm>/<run>/`. "done" means the runner finished, not that the work was good: read the report.

## 6. Make your own suite

Copy `examples/minimal`, then change four things: the tasks (`tasks/`), the hidden checks (`files/checks/scenarios/`), the brief (`prompts/standing_brief.md`), and the package name in `stages/smoke.yaml` and `stages/gate.yaml`. The [suite authoring guide](suite-authoring.md) walks through it. You can also ask an AI assistant: the `suite-design` skill in `.claude/skills/` does it for you, starting from the blueprint.

Have a 0.x suite (a folder with `suite.json`)? `uv run agenttrial migrate-suite <old-suite> --blueprint blueprints/longitudinal-python --out <new-folder> --name <name>` copies it into the new format and leaves the old folder untouched.

## Exit codes

0 done, 1 unexpected error, 2 bad usage, 3 invalid suite, 4 not found, 5 conflict (exists, locked, changed, finished range, or a run from the 0.x line), 6 a task stalled (resume it), 7 infrastructure (a stage failed, or Docker, git or an image is missing).

## Advanced options

- **Compare setups:** a second arm in the same experiment (`--arm with-guide --context guide.md`); arms never share a workspace. See [running experiments](experiments.md).
- **Fork:** `--fork-from other-arm:run-01@task_05 --run-id run-02` starts from another run's code after `task_05`; `--fork-from other-experiment/arm:run-01@task_05` takes it from another experiment.
- **Limits:** `--max-rounds` (rounds per task; `--max-iters` still works) and `--max-task-tokens`.
- **Your own flow, stages or language:** edit the files of the blueprint (see its [README](../../blueprints/longitudinal-python/README.md), "What you can change"), or read [the schemas](../../schemas/README.md) and [ADR-0013](../adr/0013-flow-runner-and-stage-model.md).
- **All commands and flags:** [cli.md](../reference/cli.md).
