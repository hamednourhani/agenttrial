# Guide: Running Experiments

Recipes for the things you do after the [quick start](quickstart.md): compare setups, resume, replicate, fork, read results. Every command is `agenttrial ...`; flags are in the [CLI reference](../reference/cli.md).

A reminder of the words: an **experiment** is one folder holding a frozen suite; an **arm** is a named setup inside it; a **run** is one replicate of an arm.

## Compare two setups (arms)

Two arms of one experiment share the same frozen suite and differ only in their treatment flags.

```bash
uv run agenttrial run --runs-root ~/runs --experiment guide-test --suite my-suite \
  --arm control --model my-model --base-url https://api.example.com/v1 --api-key-env MY_KEY --yes
uv run agenttrial run --runs-root ~/runs --experiment guide-test \
  --arm with-guide --context guide.md \
  --model my-model --base-url https://api.example.com/v1 --api-key-env MY_KEY --yes
```

`--suite` is needed the first time only. Change **one** thing between arms. `--context` takes a file or folder (repeatable); the guide is shown to the agent as context, and it is frozen with the arm. Keep a control arm with nothing extra.

## Replicate (more runs of one arm)

One run is one sample. To see the spread, run the same arm again with a new run id; runs are listed separately and never averaged.

```bash
uv run agenttrial run --runs-root ~/runs --experiment guide-test --arm control --run-id run-02 \
  --model my-model --base-url https://api.example.com/v1 --api-key-env MY_KEY --yes
```

## Resume

Run the same command again. A finished task is never repeated.

| It stopped with | Meaning | What to do |
| --- | --- | --- |
| exit 6 | a task stalled (no pass in `max_rounds`, or a stage error in the loop) | run the same command again; the task restarts from its start, and the old attempt's results are kept under `results/stalled/` |
| exit 7 | infrastructure: a stage crashed or timed out, or Docker, git or an image is missing | fix the machine, run the same command again |
| exit 5 | a conflict: another process holds the run, the suite or arm changed, or the `--tasks` range is already finished | read the message; use a new `--arm` for a changed treatment |
| exit 0 with `--tasks` | you asked for part of the tasks | give the next range, or drop `--tasks` |

Raise a limit when resuming with `--max-rounds` or `--max-task-tokens`; limits are operational and may differ between invocations. Treatment flags may not.

## Fork

Start a new run from another run's code after a chosen task, to test a change from the same starting point:

```bash
uv run agenttrial run --runs-root ~/runs --experiment guide-test \
  --arm variant --run-id run-02 --fork-from control:run-01@task_05 \
  --model my-model --base-url https://api.example.com/v1 --api-key-env MY_KEY --yes
```

The syntax is `[<experiment>/]<arm>[:<run_id>][@<task_id>]`; it needs a new `--run-id`.

## Run a part of the tasks

`--tasks task_01..task_03` runs those tasks. Use it for a cheap first look, then run the same command with the next range.

## Read the results

```bash
uv run agenttrial status --runs-root ~/runs --experiment guide-test
uv run agenttrial report --runs-root ~/runs --experiment guide-test
```

`REPORT.md` per run lists, for every task: rounds, tokens, cost (when prices were given), whether it passed, and regressions (earlier scenarios that now fail). The agent's final code is in `code/<arm>/<run>/`. Read the numbers honestly: one run per arm is a single sample, a stall or a null result is a result, and usage is self-reported by the stage. See [observability](../reference/observability.md) for every file.

## Cost control

- Run the free stub first.
- Use `--tasks` for a first look.
- Set `--max-task-tokens` (the default flow brakes at 20 million tokens per task).
- Keep keys in your shell: `--api-key-env NAME` passes a name, never a value.
