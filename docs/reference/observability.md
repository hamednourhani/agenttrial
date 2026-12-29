# Reference: What a Run Records, Check Codes and No Silent Degradation

This page says what you can see while a run happens, what is written to disk, and which problems are never hidden. Read it when you watch a run, read a result folder, or add a check. Authoritative: [ADR-0006](../adr/0006-operator-observability-and-no-silent-degradation.md), [ADR-0016](../adr/0016-recording-rules.md), [ADR-0019](../adr/0019-runner-state-retries-and-brakes.md).

## 1. The rule

**Every problem has a name, and nothing is hidden.** A problem is a check code. Each code is declared in one list, raised in the source, and asserted by a test. A bad stage result (missing, invalid, timed out, crashed) is an **infrastructure error**, never a task failure. The runner records what a stage wrote verbatim after scrubbing; it does not judge it (INV-04, INV-09).

## 2. What you see while it runs

- **The plan, before anything starts:** who may read and write which folder, which environment each stage uses, which have network, what the snapshot tracks, and a list of warnings (for example "agent: network is 'bridge'", or, for a stage on the `host` environment, that nothing enforces its folder lists and a container should be used). Without `--yes` you must confirm it. `agenttrial inspect <suite>` prints the same plan without running.
- **Progress lines** on standard error, one per finished task.
- **A last line:** `done: N task(s) finished`, or the stall or infrastructure reason. The exit code says which (see the [CLI reference](cli.md)).
- **`agenttrial status`** at any time: `created`, `running`, `partial`, `interrupted`, `stalled`, `finished` per run. A run that is held by a live process shows as running.

## 3. What lands on disk

```
<runs-root>/<experiment>/
 provenance.yaml     file hashes of the snapshot, tool version; written last
 snapshot/        frozen copy of the suite (never edited)
 arms/<arm>/       the frozen treatment of each arm
 runs/<arm>/<run>/
  plan.txt, confirmed  the plan that was shown and the confirmation
  frozen.json      hash of flow + treatment; a resume must match
  state.yaml       where the run is (task, try, tokens, tasks done, stalled)
  git/          snapshots of the workspace after each attempt
  results/
   record.jsonl     one line per stage execution, in order
   tasks/<task>/<stage>/[try-N/]attempt-N/{result/result.json, log.txt, outcome.json}
   stalled/       results of earlier attempts of a task that was restarted
  REPORT.md       written by `agenttrial report`
 workspaces/<arm>/<run>/ the shared workspace stages work in
 code/<arm>/<run>/    a clean export of the code the stages wrote
 .locks/         one lock per run (holds the pid)
```

`result.json` is what a stage wrote: `status` (`pass`, `fail`, `error`, `skipped`), a one-line `summary`, optional `details` and optional self-reported `usage` (tokens, cost, steps). The report labels usage as self-reported.

## 4. Scrubbing

Everything the runner records passes through the scrubber. Local paths are replaced as each stage ends. **Secrets are hidden in one mandatory last step** when an invocation ends: the runner looks for their shape and for the long values of its own shell, with no variable names, best effort (a secret it cannot recognize can get through). One more rule: a value from a shell variable whose NAME contains `key`, `token`, `secret` or `passw` is hidden from 6 characters on; other short values are too common to guess at, so they are not hidden. A **finding** records only its kind (for example that a secret or a path was found), and a **finding** records only its kind never the value. A file that cannot be scanned (a symlink, a very large or binary file) is recorded as a `not_scanned` finding, so a leak cannot hide behind it. Secrets reach a container by name (`-e NAME`), never as a value on the command line.

## 5. Check codes

Three families. A code is stable; the wording may be improved.

**Suite compile (`validate`, exit 3).** `SHAPE` (a file does not match its kind; also a duplicate task id), `NAME_MISMATCH`, `FLOW_UNKNOWN`, `STAGE_UNKNOWN`, `STAGE_TWICE`, `ENV_UNKNOWN`, `FILE_MISSING`, `DATA_OVERLAP`, `READ_UNPROVIDED`, `WRITE_OVERLAPS_SUITE`, `RESULTS_NOT_EARLIER`, `ARM_UNKNOWN`, `ARM_STAGE_UNKNOWN`, .

**Preflight (before the first stage).** `ENV_TYPE_MISSING`, `UNENFORCED`, `REQUIREMENT` (for example a missing image or engine, or a variable a stage takes from the host that is not set), `RUN_INVALID` (a stage's `run` block is not accepted by its environment), `GIT_MISSING`.

**Runtime (recorded in the run).** `RT_INPUT_MISSING`, `RT_RESULT_MISSING`, `RT_RESULT_INVALID`, `RT_TIMEOUT`, `RT_CRASH` (all are infrastructure errors), `RT_SCRUB`, `RT_SKIPPED`, `RT_BRAKE_TASK_TIMEOUT` and `RT_BRAKE_TOKEN_CAP` (a task stopped by a limit, not a fail), `RT_LOOP_STALLED` (a loop used all its tries without a pass; resumable), `RT_LOOP_STAGE_ERROR` (a stage error inside a loop; resumable), `RT_ATTEMPTS_EXHAUSTED`, `RT_FROZEN_MISMATCH` (a resume with a changed flow or arm is refused), `RT_NOT_CONFIRMED`.

The authoritative list, with one line per code, is in `src/agenttrial/flow/compile.py`, `preflight.py` and `runner.py`; a test keeps the source and the tests in step.

## 6. Resume and what survives

A stall, a stage error or a crash stops the run and keeps everything. Running the same command again resumes: a finished task is never repeated, and a stalled task restarts from the git snapshot taken at its start, with the old attempt's results moved to `results/stalled/`. An attempt that was interrupted still counts, so nothing is retried forever.
