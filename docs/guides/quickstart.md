# Quick start (flow runner)

Goal: run one experiment in about ten minutes. Free first, then with a model.

You need Python 3.11+, [uv](https://docs.astral.sh/uv/), Docker, and a clone of this repository. Run every command from the repository root. (`blueprints/` and `docker/` live in the repository, not in the installed package.) The commands start with `uv run python -m agenttrial.flowio`; once the flow runner replaces the old command they become `agenttrial`.

## 1. Build the images once

```bash
uv sync
docker/build.sh          # builds the two stage images and prints their ids
```

## 2. Get a suite in the flow format

A suite is a folder of tasks, hidden scenarios and a brief. The shipped `examples/minimal-v1` is a small one. `migrate-suite` copies a 0.7.0 suite into the flow format and uses a **blueprint** (a ready-made flow; here [longitudinal-python](../../../blueprints/longitudinal-python/README.md)) for the stages. Your old folder is not touched.

```bash
uv run python -m agenttrial.flowio migrate-suite examples/minimal-v1 \
  --blueprint blueprints/longitudinal-python --out /tmp/my-suite --name my-suite
uv run python -m agenttrial.flowio validate /tmp/my-suite   # "valid", or every problem listed
uv run python -m agenttrial.flowio inspect  /tmp/my-suite   # the plan: who may read and write what
```

No 0.7.0 suite of your own? Write one the way [suite-authoring](../../guides/suite-authoring.md) says (the suite-design skill does it for you), then migrate it.

## 3. Run it for free with the stub agent

The stub agent replays a script instead of calling a model. `examples/minimal-v1/stub_script.json` is one for the example (it needs one entry per task).

```bash
uv run python -m agenttrial.flowio run --runs-root ~/runs --experiment try-01 \
  --suite /tmp/my-suite --arm stub --agent stub \
  --stub-script examples/minimal-v1/stub_script.json --yes
```

The plan is printed first. Without `--yes` you are asked to confirm it. It ends with `done: 2 task(s) finished`.

## 4. Run with a model

```bash
export MY_KEY=...                      # the key stays in your shell, never on the command line
uv run python -m agenttrial.flowio run --runs-root ~/runs --experiment exp-01 \
  --suite /tmp/my-suite --arm control \
  --model my-model --base-url https://api.example.com/v1 --api-key-env MY_KEY \
  --price-input-uncached 0.15 --price-input-cached 0.003 --price-output 0.6 \
  --tasks task_01..task_01 --yes
```

`--tasks task_01..task_01` runs one task: a cheap first look. The three `--price-...` flags are needed for a cost in the report; without all three it shows `n/a`.

**Resume:** if a run stops (exit 6 or 7) or you used `--tasks`, run the same command again. Repeating the same flags is fine; changed flags are refused (use a new `--arm`). A finished `--tasks` range is refused so nothing is paid for twice; give the next range or drop `--tasks`.

## 5. Look at the result

```bash
uv run python -m agenttrial.flowio status --runs-root ~/runs --experiment exp-01
uv run python -m agenttrial.flowio report --runs-root ~/runs --experiment exp-01
```

`report` writes `REPORT.md` for every run (rounds, tokens, cost, regressions per task). The agent's code is in `~/runs/exp-01/code/<arm>/<run>/`.

## Exit codes

0 done, 1 unexpected error, 2 bad usage, 3 invalid suite, 4 not found, 5 conflict (exists, locked, changed, finished range), 6 a task stalled (resume it), 7 infrastructure (a stage failed, or Docker, git or an image is missing).

## Advanced options

- **Compare setups:** a second arm in the same experiment (`--arm with-guide --context guide.md`); arms never share a workspace.
- **Fork:** `--fork-from other-arm:run-01@task_05 --run-id run-02` starts from another run's code after `task_05`; `--fork-from other-experiment/arm:run-01@task_05` takes it from another experiment.
- **Limits:** `--max-rounds` (rounds per task; `--max-iters` still works) and `--max-task-tokens`.
- **Your own flow, stages or language:** edit the files of the blueprint (see its README, "What you can change"), or read [the schemas](../schemas/README.md) and [ADR-0013](../adr/0013-flow-runner-and-stage-model.md).
- **All commands and flags:** [cli.md](cli.md).
