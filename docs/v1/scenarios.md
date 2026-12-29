# Scenarios: does the proposed design hold?

Purpose: stop deciding rule by rule. Each scenario below is walked through the **current proposed design** ([ADR-0013](adr/0013-flow-runner-and-stage-model.md) to [ADR-0021](adr/0021-release-1-0-0-and-deprecation.md)) so you can see the whole picture and mark each one as right or wrong. Every scenario ends with a verdict: **Works**, or **Hole** (the design does not answer it yet, with the question to decide).

## The model in one screen

- A **flow** is a list of stage names and, for each stage, **what is passed into it** (explicit wiring).
- Every stage has three folders, named from its unique name: `<stage>-read` (read only), `<stage>-write`, `<stage>-result`. In the stage they are `/read`, `/write`, `/result`.
- The runner mounts only those three folders. A stage file grants no access; only the flow does.
- Before a run the runner shows the **plan** (stages, environments, data flow, warnings) and asks for confirmation.
- The runner is **blind**: it runs the stages, records every result as returned, counts attempts, watches a clock, and keeps its own state file. It decides nothing about results (phase 1).

Notation in the examples: `stage: {read: [sources]}`. A source is suite data by name (`task`, `scenarios`), another stage (its `write` folder), or `<stage>.result` (its result folder).

---

## S1. Today's experiment, written as a flow (phase 1)

Two tasks; the agent writes code, a build check and hidden scenarios run, a report is made.

```yaml
task:
  - write:        {read: [task, prompts]}
  - build-check:  {read: [write]}
  - acceptance:   {read: [write, scenarios]}
  - report:       {read: [build-check.result, acceptance.result]}
```

Runner: runs the four stages in order for task 1, then for task 2; stores each stage's three folders per attempt; writes `state.yaml` before and after each stage; records `pass`, `fail` or `error` as returned.
**Verdict: Works** for one pass per task. Today's "try again until the gate passes" is **not** in phase 1 (see S4).

## S2. Task 2 continues the code of task 1

The agent must start task 2 from the code it produced for task 1. This is the core of a longitudinal experiment.

The design does not say how. The `write` folder of task 1 has the code; the `write` stage for task 2 starts with an empty `/write`.
Proposal: a stage may be marked to **carry its own `write` folder across tasks** (the next task starts from a copy of the previous task's final `write` folder). Fork (S11) uses the same mechanism.
```yaml
  - write:  {read: [task, prompts], carry: write}
```
**Verdict: Hole.** Decide: is `carry` on the stage the right way, or should the flow say it as a source (`write@previous-task`)?

## S3. Hidden tests must never reach the agent

```yaml
  - write:       {read: [task, prompts]}          # scenarios not wired
  - acceptance:  {read: [write, scenarios]}
```
The runner does not know which data is secret and does not know which stage is the agent: every stage is treated the same. Whether the agent gets the hidden tests is decided only by what the flow wires into its folders. Editing a stage file changes nothing; editing the **flow** is what grants access, and the plan screen lists every source going into every stage, so the user sees it before the run.
**Verdict: Works.** The protection is the single place that grants access (the flow) plus the confirmation of the plan. No `hidden` flag, because the runner must not know roles.

## S4. The gate fails and the agent must try again (phase 2)

Today's loop: agent, gate says fail, the agent gets feedback, tries again, up to N rounds.
```yaml
task:
  - write:       {read: [task, prompts, acceptance.result@previous-round]}
  - build-check: {read: [write]}
  - acceptance:  {read: [write, scenarios]}
repeat: {until: acceptance, max_rounds: 5}       # phase 2
```
The `write` stage receives the previous round's gate result as input. The gate's output is a **result**, so how much of it the agent may see (today: at most 15 failures, never the scenarios) must be a stage decision: the gate writes a separate, capped `feedback` file into its `result` folder, and the flow wires only that.
**Verdict: Hole (phase 2).** Needs: the `@previous-round` source, a loop definition, and a rule that the gate prepares what is safe to show. Not built in phase 1.

## S5. A stage crashes or times out

`acceptance` has `retry: {max_attempts: 2, when: [error, timeout]}`. The first attempt times out, the second passes.
Runner: `attempt-1` and `attempt-2` folders both kept; state shows `attempts: 2`; the log has both; downstream stages read attempt 2 only. A `fail` is never retried.
**Verdict: Works.**

## S6. The runner itself dies in the middle of a stage

State says `acceptance: attempts: 1, status: running`. Resume reads the state file (not the logs), counts that attempt as used, and continues. The frozen hash is checked first.
**Verdict: Works.** (A stage with side effects may have half-run; the docs say so.)

## S7. A judge before the gate, in three arms

- Arm `plain`: no judge.
- Arm `judge-report`: a judge stage is added before `acceptance`; its result goes only to the report.
- Arm `judge-fix`: the same judge, and its feedback is also wired into `write` (needs loops, phase 2).

```yaml
# treatment of judge-report
add_stages:
  - judge: {insert: {before: acceptance}, read: [task, write]}
report: {read_add: [judge.result]}
```
The plan for each arm shows the judge and who receives what. Hashes differ; the report lists the difference.
**Verdict: Works** for report-only. **Hole (phase 2)** for ask-fix (S4).

## S8. Comparing two models

Arm `model-b` sets `MODEL: model-b` in the `write` stage's environment variables. Nothing else differs.
**Verdict: Works.**

## S9. An extra stage that writes to a database

A `persist` stage reads the results, needs the network and a password. It lists `pass_env: [DB_PASSWORD]` and `network: bridge`.
The plan shows a **warning**: network on, and the name of the variable passed from the host (never the value). The scrubber knows the name and labels any finding.
**Verdict: Works.**

## S10. No container engine on this machine (for example some CI)

Stages with an environment of type `container` fail the preflight with every problem listed. Stages on the host environment run, but cannot enforce read scope, so they must carry `unenforced: [read]`. The plan prints it in red; the run log and the report record it.
**Verdict: Works.**

## S11. Fork from task 3 of an existing arm

A new arm starts from the state after task 3 of arm `plain`, and continues with its own flow (for example with a judge).
It needs: the `write` folder of task 3 of the source arm as the starting folder (the same carry mechanism as S2), the frozen suite, and the new arm's own hash. The report marks tasks 1 to 3 as inherited.
**Verdict: Hole**, tied to S2: depends on the carry mechanism.

## S12. Logs are turned off

Resume uses `state.yaml` and the attempt folders; nothing reads the logs. Findings and verbatim results are still in the `result` folders.
**Verdict: Works.** (Decide separately which parts of the "verbatim record" live in result folders and which only in logs.)

## S13. A model copies a planted secret

A canary label is planted for one arm and wired into the `write` stage's read folder. The agent writes it into a source file and a log line. The scrubber redacts both and records two findings (label, stage, place, count), never the value.
**Verdict: Works.**

## S14. A flow with no deciding stage (observe only)

Only `write` and `report`. Nothing decides; every result is recorded; no pass or fail label exists for the task.
**Verdict: Works** (this is exactly phase 1).

## S15. An image tag moved after the experiment started

Tags are resolved to digests once at the start and frozen in the arm's hash. A resume uses the same digest. A changed flow or environment file is refused ("frozen").
**Verdict: Works.**

---

## What the scenarios found

| # | Hole | Needs | When |
|---|---|---|---|
| S2, S11 | How the workspace carries from task to task, and into a fork | a `carry` rule (or an `@previous-task` source) | phase 1 (the skeleton must settle it) |
| S4, S7 | Loops, feedback to the agent, the deciding stage | `@previous-round`, `repeat`, a capped `feedback` file written by the gate | phase 2 |

Everything else works with the design as written. (S3 is settled: the runner knows no roles, so there is no `hidden` flag.)
