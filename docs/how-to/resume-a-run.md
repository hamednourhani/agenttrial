# How to resume a run

A run can stop before the end: a task used all its tries, Docker went away, you pressed Ctrl-C, or you ran only part of the tasks. In every case you continue it the same way: **run the same command again.** Nothing that finished is run again, and nothing is lost.

## Example

The free `wrong` arm of the starter never gets task 1 right, so it stops on purpose:

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment try-01 \
  --arm wrong \
  --yes
```

```
stalled: 0 task(s) finished
E_STALLED: the task stalled (max_tries); the run can be resumed
```

The exit code is 6. To give it more tries, run the same command again, here with a higher limit:

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment try-01 \
  --arm wrong \
  --max-tries 5 \
  --yes
```

## What to do, by exit code

| Exit | What happened | What to do |
| --- | --- | --- |
| `6` stalled | a task used all its tries without a pass | read the last result of the task (see below), then run the same command again. You may raise `--max-tries` (it replaces the limit of every loop, see below). |
| `7` infrastructure | a stage ended in `error` (it crashed, timed out or wrote no valid result), or Docker, git, an image or a key is missing | fix the machine (start Docker, export the key), then run the same command again |
| `5` conflict | another process is running this run, an arm's folder changed, or the `--tasks` range is already finished | read the message. For a changed arm, use a new arm name. For a finished range, give the next range. |
| `0` with `--tasks` | you asked for part of the tasks, and they finished | give the next range, or drop `--tasks` |

All exit codes are in the [command reference](../reference/cli.md#exit-codes).

## What happens to a stalled task

When you resume, the stalled task starts again from the beginning, with all its tries. Its folders are put back to how they were before the task started, so the new attempt does not build on the failed one. The results of the failed attempt are kept under `results/stalled/`, so you can still read them.

To see why a task stalled, look at its last results:

```bash
agenttrial status \
  --runs-root ~/runs \
  --experiment try-01
grep '"event": "stage"' ~/runs/try-01/runs/wrong/run-01/results/record.jsonl | tail -n 2
```

`record.jsonl` has one line per event; the `stage` lines are the stage runs, each with its `status` and its one-line `summary` (for the starter gate: `0 of 1 answers right`). The line with `"event": "stop"` says why the run stopped, for example `"reason": "max_tries"`.

## Run the tasks in parts

`--tasks` runs a range of tasks. Use it to spend a little first, then go on:

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment try-01 \
  --arm stub \
  --run-id run-03 \
  --tasks task_01..task_01 \
  --yes
agenttrial run \
  --runs-root ~/runs \
  --experiment try-01 \
  --arm stub \
  --run-id run-03 \
  --yes
```

The first command runs task 1 (the run is now `partial`). The second runs what is left. Asking again for a range that already finished is refused, so nothing is paid for twice.

## What you can change when you resume

- **Yes:** `--max-tries`, `--tasks`. They are limits on this invocation, not part of the arm. `--max-tries` replaces the limit of **every** loop, inner ones too. With the ready-made blueprints (an inner loop of 4 and an outer loop of 10), `--max-tries 3` allows at most 3 x 3 = 9 agent turns per task, and `--max-tries 12` allows up to 12 x 12 = 144.
- **No:** the arm. A frozen arm never changes; to test something else, use a new `--arm`.
- **No:** the suite or the blueprint. `run` uses the frozen copy and never builds again.

## Next

- [Read the results](read-the-results.md).
- [How loops and tries work](../concepts/loops.md): why a task stalls.
