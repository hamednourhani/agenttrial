# ADR-0019: Explicit Runner State, Retries and Blind Brakes

- **Status:** Proposed (accepted when the 1.0 branch is merged)
- **Date:** 2026-12-28
- **Enforced by:** `test_resume_continues_a_halted_run_and_discards_partial_edits`, `test_an_interrupted_attempt_counts_so_nothing_is_retried_forever`, `test_a_timeout_is_retried_from_a_clean_copy_of_the_stage_folders`, `test_the_task_time_brake_skips_the_rest_and_records_why`.
- **Design record:** [RFC-0004](../design/0004-flow-runner-and-stage-model.md), section 3.10.

## Context
Retries, time limits and resume need counters. If the runner derived them from the logs, turning logs off or changing their format would break retries. Logs are for observing a run.

## Decision
1. **State is explicit and separate from the logs.** The runner keeps a `FlowState` file (`state.yaml`) and per-attempt result folders (`results/tasks/<task>/<stage>/[round-R/]attempt-N/result/`; setup and finish use `results/<phase>/...`); the workspace is shared and is snapshotted by the runner at the end of each task. Resume reads these, never the logs, which may be off, changed or deleted.
2. **Written atomically** (temp file, then rename), **before** a stage starts (`attempt N started`) and after it ends. A crash during an attempt still counts it on resume, so a stage that crashes the runner cannot be retried forever. The state holds the frozen hash; a different hash is refused.
3. **Retry is a stage attribute applied by the runner** and never seen by the stage: `retry: {max_attempts, when: [error, timeout]}`. Default: no retry. A `fail` result is never retried (it is an answer; acting on it is a loop, phase 2). Every attempt is recorded. Downstream stages read the last attempt's outputs only.
4. **Blind brakes.** The runner counts and watches a clock but never reads results. Phase 1 has `limits.task_timeout_seconds` in the flow (active time, so time while a run was stopped does not count). Phase 2 adds a round limit for loops. A tripped brake ends the task with `stop_reason` recorded, never labeled fail.
5. **Who decides where to go next** is the flow and the stages (phase 2). A stage alone can never be the only thing that stops a loop.

## Consequences & Trade-Offs
- **Pros:** resume and limits do not depend on observability; a runaway loop or slow task is always stopped; every attempt is visible.
- **Cons:** a second place that records progress (state file next to logs); retrying a stage with side effects (a database write) may repeat them, so the default is no retry and the docs say so.

## Revisit When
Phase 2 designs loops, or state needs to be shared across machines.
