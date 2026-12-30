# What a run records

What you see while a run happens, what is written to disk, how secrets are kept out, and every check code. Read it when you watch a run, dig into a result folder, or meet a code you do not know. For a guided tour, see [read the results](../how-to/read-the-results.md).

## 1. The rule

**Every problem has a name, and nothing is hidden.** Each problem the tool can find has a check code (section 5). A stage result that is missing, broken, too slow or from a crashed program is an **infrastructure error**, never a task fail. The runner records what each stage wrote, word for word (after hiding secrets), and does not judge it. Stalls and errors stay in the record and the report.

The design reasons are in [ADR-0006](../adr/0006-operator-observability-and-no-silent-degradation.md), [ADR-0016](../adr/0016-recording-rules.md) and [ADR-0019](../adr/0019-runner-state-retries-and-brakes.md).

## 2. What you see while it runs

- **The plan, before anything starts:** which stage may read and write which folder, where each stage runs, which have a network, which variables they take from your shell, and warnings (for example a stage on the host, where nothing is enforced). Without `--yes`, you confirm it first. `agenttrial inspect` prints the same plan without running.
- **Progress lines** on standard error: one for every stage that ends, and one for every finished task, each with the time. They show the stage, its try inside a loop, the status and summary the stage wrote, and the seconds it took:

  ```text
  01:52:55 task_01 agent try 1: pass (turn completed) 102s
  01:53:07 task_01 smoke try 1: pass (smoke check passed) 12s
  01:53:19 task_01 gate try 1: pass (13/13 active scenarios pass) 11s
  01:53:19 task_01 metrics: pass (metrics collected) 1s
  01:53:19 task_01 finished (1 finished so far)
  ```

  The same facts are in `results/record.jsonl`; the lines only let you watch a long run. A stage's own output goes to its `log.txt`, which is written when the stage ends.
- **A last line:** `done: N task(s) finished`, or why it stopped (for example `E_STALLED: the task stalled (max_tries); the run can be resumed`). The [exit code](cli.md#exit-codes) says the same.
- **`agenttrial status`**, at any time, from another terminal: each run's state, the task it is on and its tries, and how many tasks are done (`a:run-01 running task_03 (loop-1 try 2), 2 of 23 tasks done`).

## 3. What lands on disk

```
<runs-root>/<experiment>/
  provenance.yaml          file hashes of the snapshot and the tool version; written last
  snapshot/                the frozen suite, and the blueprint in snapshot/blueprint/ (never edited)
  arms/<arm>/              the frozen arm folder of each arm
  runs/<arm>/<run>/
    plan.txt, confirmed    the plan that was shown, and its confirmation
    frozen.json            the hash of the flow and the arm; a resume must match it
    state.yaml             where the run is: task, tries, tasks done, stalled or not
    git/                   snapshots of the written folders after every step
    results/
      record.jsonl         one line per event, in order (see below)
      tasks/<task>/<stage>/[try-N/]attempt-N/
        result/result.json what the stage wrote
        log.txt            what it printed
        outcome.json       how the program ended, as the runner saw it (exited, timed out, crashed; exit code)
      stalled/             results of earlier attempts of a task that was started again
    REPORT.md              written by `agenttrial report`
  workspaces/<arm>/<run>/  the folder the stages work in
  code/<arm>/<run>/        a clean copy of the code the stages wrote
  .locks/                  one lock per running run
```

**`record.jsonl`** has one JSON object per line. The `event` field says what it is:

| `event` | Meaning |
| --- | --- |
| `stage` | one stage run: `unit`, `stage`, `loop`, `try`, `attempt`, `status`, `summary`, `seconds`, `exit_code`, `usage`, `check`, `cause`, `findings`, `unenforced` (the access lists the stage opted out of; empty in a container) |
| `try` | a loop started a try |
| `decided` | a loop passed |
| `exhausted` | a loop used all its tries |
| `stop` | the run stopped: `reason` and `check` (for example `RT_LOOP_STALLED`) |
| `forked` | the run started from another run's code: `inherited` (the tasks taken over) and `commit` |
| `limits` | the limits of this invocation (`max_tries`, task range) |
| `redaction` | the last secret-hiding pass: how many files changed, how many findings |

In a `stage` line, `status` and `summary` are the stage's own words. `check` is empty unless the runner had to add something itself (for example `RT_TIMEOUT`, `RT_SKIPPED`). `usage` is what the stage reported, or `"not reported"`.

## 4. How secrets and local paths are kept out

Everything the runner saves passes through a scrubber.

- **Local paths** (your home folder, the runs folder) are replaced as each stage ends.
- **Secrets** are hidden in one last pass when an invocation ends. The scrubber looks for the shape of common keys and tokens, and for the long values of variables in your shell. A shell variable whose **name** contains `key`, `token`, `secret` or `passw` is hidden from 6 characters on. This is best effort: a secret with no known shape, in a variable with a plain name, can get through.
- **Findings** say only what was found and where (for example "a secret in a log"), never the value. A file that cannot be scanned (a link, a very large or binary file) is recorded as a `not_scanned` finding, so nothing hides behind it.
- **Keys reach a stage by name.** A container gets `-e AGENT_API_KEY`, never the value on a command line.

## 5. Check codes

A code never changes; its wording may get clearer. The same list is in the source (`src/agenttrial/flow/compile.py`, `preflight.py`, `attempt.py`); a test checks that every code is raised in the source and covered by a test.

**When checking a suite** (`validate`, `inspect`, `build`; exit 3):

| Code | The problem |
| --- | --- |
| `SHAPE` | a file does not match its kind (a missing or unknown field, a duplicate task id) |
| `NAME_MISMATCH` | a file's `name` is not the name it is stored under |
| `BLUEPRINT_MISSING` | no valid blueprint was given |
| `BLUEPRINT_MISMATCH` | the blueprint given is not the one the suite names |
| `NEEDS_MISSING` | the suite does not supply a workspace name the blueprint needs |
| `FLOW_UNKNOWN` | the blueprint's flow does not exist |
| `STAGE_UNKNOWN` | the flow lists a stage that has no stage file |
| `STAGE_TWICE` | a stage appears twice in the flow |
| `ENV_UNKNOWN` | a stage names an environment that does not exist |
| `FILE_MISSING` | a file the suite or arm brings does not exist |
| `DATA_OVERLAP` | two suite folders land on the same workspace path |
| `READ_UNPROVIDED` | a stage reads a path that nothing provides (no suite data, no earlier stage) |
| `WRITE_OVERLAPS_SUITE` | a stage writes into suite data |
| `RESULTS_NOT_EARLIER` | a stage asks for the results of a stage that is not earlier |
| `ARM_UNKNOWN` | the arm does not exist |
| `ARM_STAGE_UNKNOWN` | an arm changes a stage that is not in the flow |

**Before the first stage** (`build`, `run`; exit 7, or 3 for `RUN_INVALID` and `UNENFORCED`):

| Code | The problem |
| --- | --- |
| `ENV_TYPE_MISSING` | no component knows this environment type |
| `UNENFORCED` | a stage runs where its folder lists cannot be enforced, and its file does not say so in `unenforced` |
| `REQUIREMENT` | something a stage needs is missing: a container engine, an image, a variable it takes from your shell |
| `RUN_INVALID` | a stage's `run` block is not accepted by its environment |
| `GIT_MISSING` | git is not installed (the runner keeps its snapshots in it) |

**During a run** (in `record.jsonl`):

| Code | What happened |
| --- | --- |
| `RT_INPUT_MISSING` | a folder the stage needs does not exist, so it did not run (error) |
| `RT_RESULT_MISSING` | the stage wrote no `result.json` (infrastructure error) |
| `RT_RESULT_INVALID` | its `result.json` is not a valid result (infrastructure error) |
| `RT_TIMEOUT` | it ran longer than `timeout_seconds` (infrastructure error) |
| `RT_CRASH` | it crashed or could not start (infrastructure error) |
| `RT_SCRUB` | the scrubber hid something; findings are recorded without values |
| `RT_SKIPPED` | the stage was turned off by the arm, or not reached |
| `RT_BRAKE_TASK_TIMEOUT` | the task used its `task_timeout_seconds` and stopped (not a fail) |
| `RT_LOOP_STALLED` | the outer loop used all its tries without a pass (exit 6, resumable) |
| `RT_LOOP_STAGE_ERROR` | a stage inside a loop said `error` (exit 7, infrastructure error, resumable) |
| `RT_ATTEMPTS_EXHAUSTED` | an attempt was interrupted too often; interrupted attempts count, so nothing repeats forever |
| `RT_FROZEN_MISMATCH` | a resume with a different flow or arm than the frozen one is refused |
| `RT_NOT_CONFIRMED` | the plan was not confirmed, so nothing ran |

## 6. Resume and what survives

A stall, a stage error or a crash stops the run and keeps everything. Running the same command again continues it: a finished task is never repeated, and a stalled task starts again from the snapshot taken at its start, with the old attempt's results moved to `results/stalled/`. See [resume a run](../how-to/resume-a-run.md).
