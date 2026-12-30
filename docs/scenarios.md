# Scenarios: does the proposed design hold?

Each scenario below is walked through the design ([ADR-0013](adr/0013-flow-runner-and-stage-model.md) to [ADR-0024](adr/0024-suites-name-a-blueprint-and-build-comes-before-run.md)) so the whole picture can be checked at once. Every scenario ends with a verdict: **Works**, or **Hole** (the design does not answer it yet, with the question to decide).

## The model in one screen

- There is **one workspace** per run. Paths are relative to its root.
- The **flow lists, per stage, the folders it may `read` and `write`**, and which earlier stages' `results` it receives. Stage files grant nothing.
- The runner exposes **only those folders** to the stage (a mount in a container), at the same relative paths, plus `/result` (where it writes `result.json`) and `/results/<stage>/` (read only).
- Each attempt's result is stored by the runner in a folder it chooses, outside the workspace, so it can track results and pass them on.
- Before a run the runner **compiles and shows** which stage can read and write where, and asks for confirmation.
- The runner **knows no roles**. It does not know which stage is an agent or which data is secret.

```
 flow:
   - agent:  {read: [task.md, prompts], write: [src]}
   - tests:  {read: [src, scenarios],   write: [build]}
   - report: {read: [src], write: [report], results: [agent, tests]}
```

---

## S1. Today's experiment, written as a flow

The flow above, for two tasks. Runner: runs the three stages in order for task 1, then task 2; keeps each attempt's result; writes its state file before and after each stage; records `pass`, `fail` or `error` as returned.
**Verdict: Works** for one pass per task. "Try again until the gate passes" is S4.

## S2. Task 2 continues the code of task 1

The workspace is shared and persists, so `src/` from task 1 is still there when the agent starts task 2.
**Verdict: Works.**

## S3. Hidden tests must never reach the agent

`scenarios/` is in the workspace but only `tests` lists it in `read`. The agent's stage sees `task.md`, `prompts/` and `src/` and nothing else. Editing a stage file changes nothing; editing the **flow** is what grants access, and the plan matrix shows every path against every stage before the run.
**Verdict: Works.** The protection is that access is granted in one place and shown before the run. The runner does not know which data is secret.

## S4. The gate fails and the agent must try again

Today's loop: the gate says fail, the agent gets capped feedback, tries again, up to N tries. In this model the gate writes a capped `feedback/` folder into the workspace, and the agent's `read` list includes it on the next try.
```yaml
  - agent: {read: [task.md, prompts, feedback], write: [src]}
  - tests: {read: [src, scenarios], write: [build, feedback]}
```
In the flow this is a `loop` group (ADR-0022): `loop: {max_tries: 5, stages: [agent, tests]}`. The gate writes the capped `feedback/` folder, and the agent's `read` list includes it.
**Verdict: Works.** Built: the loop, loops inside loops, stalls and the time brake.

## S5. A stage crashes or times out

`tests` has `retry: {max_attempts: 2, when: [error, timeout]}`. The first attempt times out, the second passes. Both attempts' result folders are kept; state shows `attempts: 2`; later stages see attempt 2's result. A `fail` is never retried.
**Verdict: Works.** One thing for the skeleton: a failed attempt may have changed its write folders, so the runner may need to restore them before the retry.

## S6. The runner itself dies in the middle of a stage

State says `tests: attempts: 1, status: running`. Resume reads the state file (not the logs), counts that attempt as used, and continues after checking the frozen hash.
**Verdict: Works.** A stage with side effects may have half-run; the docs say so.

## S7. A judge before the gate, in two arms

The blueprint's flow lists a `judge` stage before `tests`: `{read: [task.md, src], write: [judge]}`; the report reads `judge`. An arm cannot add it, so the flow has it from the start.

- `judged`: nothing changes; the judge runs.
- `plain`: `stages: {judge: {enabled: false}}`; the judge is recorded as skipped.

The plan for each arm shows which stages run. Hashes differ; the report lists the difference. An ask-and-fix judge (the agent reads `judge/`) needs loops (S4).
**Verdict: Works** for report-only. ask-fix is S4 (a loop).

## S8. Comparing two models

Arm `model-b` sets `MODEL: model-b` in the agent stage's environment variables. Nothing else differs.
**Verdict: Works.**

## S9. An extra stage that writes to a database

A `persist` stage reads `report/`, needs the network and a password: `run.pass_env: [DB_PASSWORD]`, `run.network: bridge`. The plan warns: network on, and the variable name passed from the host (never the value). At the end of the run the last step hides secret-looking values everywhere, without knowing the name, and records a finding.
**Verdict: Works.**

## S10. No container engine on this machine

Stages with a container environment fail the preflight with every problem listed. Host stages run but nothing enforces their lists (the host is not isolated), so each must carry `unenforced: [read, write]`, and the plan proposes a container instead. The plan prints it as a warning; the run log records it.
**Verdict: Works.**

## S11. Fork from task 3 of an existing arm

A new arm starts from a copy of the workspace as it was at the end of task 3 of arm `plain`, with the same suite and blueprint but its own arm (for example one that turns a stage off). The new run copies the code, not the results: its report has rows only for the tasks it ran itself, and its "Tasks finished" count includes the inherited tasks.
**Verdict: Works**, given that the runner snapshots the workspace at the end of every task (needed for retries as well).

## S12. Logs are turned off

Resume uses `state.yaml` and the stored result folders; nothing reads the logs.
**Verdict: Works.**

## S13. A model copies a planted secret

A canary is placed in a path only the agent stage can read. The agent writes it into a source file and a log line. The scrubber redacts both and records two findings (label, stage, place, count), never the value.
**Verdict: Works.**

## S14. A flow with no loop (observe only)

Only `agent` and `report`. Nothing repeats; every result is recorded; no pass or fail label exists for the task.
**Verdict: Works** (a flow with no loop).

## S15. An image tag moved after the experiment started

The runner checks that the image exists (`image inspect`) and uses the tag as written. It does **not** resolve tags to digests, so a moved tag changes what a later run uses. A changed flow or environment file is refused ("frozen").
**Verdict: Hole.** Pinning is up to the blueprint author.

---

## What the scenarios found

| # | Open point | Needs | When |
|---|---|---|---|
| S5, S11 | Workspace snapshots at the end of each task, and restoring write paths before a retry | a snapshot and restore rule | the first version of the runner |
| S4, S7 | Loops (also nested) and feedback to the agent | `loop` group, a capped `feedback/` folder written by the gate | built (ADR-0022) |

Everything else works with the design as written.
