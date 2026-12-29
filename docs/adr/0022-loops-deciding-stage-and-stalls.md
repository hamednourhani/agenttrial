# ADR-0022: Loops, Nested Loops and Stalls (Phase 2)

- **Status:** Proposed (accepted when the 1.0 branch is merged)
- **Date:** 2026-12-29
- **Enforced by:** `tests/flow/test_flow_loops.py`, `tests/flow/test_flow_nested_loops.py`, check codes `RT_LOOP_STALLED`, `RT_LOOP_STAGE_ERROR`.
- **Design record:** [RFC-0004](../design/0004-flow-runner-and-stage-model.md) section 3.7 (phase 2).

## Context
Today's agent loop (agent, smoke check, gate, feedback, up to N iterations) must be expressible as data. Phase 1 is blind: it never reads `pass` or `fail`. A flow also needs a fix loop inside a larger loop (a fix stage and a gate that repeat, inside agent, judge, fix, gate), and it must work with any number of stages before, between and after the loops.

## Decision
1. **A `loop` group** may appear in the `task` phase of a flow, and inside another loop: `loop: {max_tries, stages: [entries or loops]}`; `max_tries` is optional and is 10 when left out. There is no `decides`. The runner runs the group's stages in order, try after try.
2. **One interpreted fact per stage in a loop: its status.** A stage in a loop that ends in `pass` (or `skipped`, because the arm turned it off) lets the loop go on. Any other status (`fail`) sends **that stage's own loop back to its start**: the next try begins and the stages after the failed one do not run in this try. A stage that ends in `error` stalls the task at once. When every stage in the loop passed, the loop has passed. Outside loops no status is read.
3. **A loop that runs out of tries fails the loop around it.** The outer loop starts its next try, and the inner loop starts again with fresh tries. At the outermost level it is a stall.
4. **Feedback is a folder.** A stage in a loop may read a folder that a later stage of the same outermost loop writes (it sees the previous try's content). The core knows nothing about its content; the stage that writes it caps its size.
5. **Stalls stop the run, resumably.** When the tries are used up (`max_tries`), a stage inside the loop ends in `error` (`stage_error`), or a brake trips inside the loop (`task_timeout`), the task is *stalled*, later tasks do not start, and the state keeps `stalled: true`. Outside loops a tripped brake still only ends the task (phase 1 behaviour).
6. **Resume of a stalled task** restores every tracked folder to the commit taken at the start of the task and starts it again with fresh tries, time and tokens. A crash in the middle of a try resumes inside that try; an interrupted attempt counts toward its stage's attempts.
7. **Commit on pass.** The task-end snapshot happens only when the task is complete (not stalled), so a stalled try never becomes the next task's starting point.
8. **Interface variables.** The runner gives every stage `AGENTTRIAL_UNIT` (the task id), `AGENTTRIAL_TRY`, and `AGENTTRIAL_ATTEMPT`. Stages use them; the core still holds no model or language knowledge.
9. **No token brake in the runner.** A stage that spends (a model) keeps its own budget and ends its own turn; the runner never reads `usage` ([ADR-0023](0023-the-runner-is-blind-to-stages.md)).

## Consequences & Trade-Offs
- Differs from 0.7.0: the smoke check is an ordinary stage in the loop. A failing smoke check sends the loop back at once (the gate does not run in that try), and it uses a try of its loop. The shipped blueprints put agent and smoke in an inner loop (4 tries) inside the task loop (10 tries), which is the 0.7.0 behavior; the one difference is that when the inner loop runs out the gate does not run in that try, where 0.7.0 still ran it.
- A stage's try number (`AGENTTRIAL_TRY`, the `try-<n>` result folder) is how many times that stage has started in the task, so folders never collide when loops repeat inside loops.
- The state keeps `tries` per loop id and `runs` per stage. `--max-tries` replaces the limit of every loop.
- INV-04 is wider than before: the runner reads the status of every stage inside a loop, not of one stage. It still knows no stage by name or meaning and never reads a result's content.
- A failure always goes back to the start of the loop the stage is in, never to a stage of your choice. A flow that needs more routes uses more loops.
- A loop with `max_tries` and a stage turned off by an arm: a skipped stage counts as passed.

## Revisit When
A flow needs a loop around part of the setup or finish phase, a jump to a named stage, or a decision that depends on a result's content.
