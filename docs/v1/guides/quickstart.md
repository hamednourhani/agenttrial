# Quick start (flow runner)

Goal: run one experiment in about ten minutes, for free first, then with a model.

You need Python 3.11+, `uv`, and Docker. The commands below are `python -m agenttrial.flowio ...`; once the flow runner replaces the old command, they become `agenttrial ...`.

## 1. Start from a blueprint (no flow of your own yet)

A **blueprint** is a ready-made flow. The one we ship, [longitudinal-python](../../../blueprints/longitudinal-python/README.md), runs an agent task by task and re-checks everything after each task.

```bash
docker/build.sh                      # builds the two stage images, prints their ids
python -m agenttrial.flowio migrate-suite ../my-old-suite \
  --blueprint blueprints/longitudinal-python --out ../my-suite-v1 --name my-suite-v1
python -m agenttrial.flowio validate ../my-suite-v1      # prints "valid" or lists every problem
python -m agenttrial.flowio inspect ../my-suite-v1       # prints the plan: who may read and write what
```

No old suite? Copy `docs/v1/examples/orders-go` and edit it.

## 2. Try it for free with the stub agent

The stub agent replays a script instead of calling a model. Example script `stub.json`:

```json
{"tasks": [{"task_id": "task_01", "files": {"app/__init__.py": "...your code..."}}]}
```

```bash
python -m agenttrial.flowio run --runs-root ~/runs --experiment try-01 \
  --suite ../my-suite-v1 --arm stub --agent stub --stub-script stub.json --yes
```

The plan is printed first. Without `--yes` you are asked to confirm it.

## 3. Run with a model

```bash
export MY_KEY=...                      # never put the key on the command line
python -m agenttrial.flowio run --runs-root ~/runs --experiment exp-01 \
  --suite ../my-suite-v1 --arm control \
  --model my-model --base-url https://api.example.com/v1 --api-key-env MY_KEY \
  --tasks task_01..task_02 --yes
```

`--tasks task_01..task_02` runs only the first two tasks: a cheap first look. Run the same command again without `--tasks` to continue.

## 4. Look at the result

```bash
python -m agenttrial.flowio status --runs-root ~/runs --experiment exp-01
python -m agenttrial.flowio report --runs-root ~/runs --experiment exp-01   # writes REPORT.md per run
```

The agent's code is in `~/runs/exp-01/code/<arm>/<run>/`.

## Exit codes

0 done, 2 bad usage, 3 invalid suite, 4 not found, 5 conflict (exists, locked, changed), 6 a task stalled (resume it), 7 infrastructure error (resume it).

## Advanced options

- **Compare setups:** make another arm in the same experiment (`--arm with-guide --context guide.md`) and run it; arms never share a workspace.
- **Resume:** run the same command again; finished tasks are skipped, a half-done task starts over.
- **Fork:** `--fork-from other-arm:run-01@task_05` starts from another run's code after `task_05`.
- **Limits:** `--max-iters` (rounds per task), `--max-task-tokens`.
- **Your own flow:** copy the blueprint folders into your suite and edit the files. See [the schemas](../schemas/README.md) and [ADR-0013](../adr/0013-flow-runner-and-stage-model.md).
- **Another language or stage:** see the blueprint README, section "What you can change".
