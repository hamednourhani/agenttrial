# ADR-0022: Loops, the Deciding Stage and Stalls (Phase 2)

- **Status:** Proposed (accepted when the 1.0 branch is merged)
- **Date:** 2026-12-29
- **Enforced by:** `tests/flow/test_flow_loops.py`, check codes `LOOP_DECIDER`, `RT_LOOP_STALLED`, `RT_LOOP_STAGE_ERROR`, `RT_BRAKE_TOKEN_CAP`.
- **Design record:** [RFC-0004](../design/0004-flow-runner-and-stage-model.md) section 3.7 (phase 2).

## Context
Today's agent loop (agent, smoke check, gate, feedback, up to N iterations) must be expressible as data. Phase 1 is blind: it never reads `pass` or `fail`.

## Decision
1. **A `loop` group** may appear in the `task` phase of a flow: `loop: {max_rounds, decides, stages: [entries]}`. The runner runs the group's stages in order, round after round.
2. **One interpreted fact.** The runner reads the status of the stage named in `decides` and nothing else: `pass` ends the loop and the task has passed. Every other status starts another round, until `max_rounds`. All other stages stay uninterpreted.
3. **Feedback is a folder.** A stage in a loop may read a folder that a later stage of the same loop writes (it sees the previous round's content). The core knows nothing about its content; the stage that writes it caps its size.
4. **Stalls stop the run, resumably.** When the rounds are used up (`max_rounds`), a stage inside the loop ends in `error` (`stage_error`), or a brake trips inside the loop (`task_timeout`, `token_cap`), the task is *stalled*, later tasks do not start, and the state keeps `stalled: true`. Outside loops a tripped brake still only ends the task (phase 1 behaviour).
5. **Resume of a stalled task** restores every tracked folder to the commit taken at the start of the task and starts it again with fresh rounds, time and tokens. A crash in the middle of a round resumes inside that round; an interrupted attempt counts toward its stage's attempts.
6. **Commit on pass.** The task-end snapshot happens only when the task is complete (not stalled), so a stalled try never becomes the next task's starting point.
7. **Interface variables.** The runner gives every stage `AGENTTRIAL_UNIT` (the task id), `AGENTTRIAL_ROUND`, `AGENTTRIAL_ATTEMPT`, and `AGENTTRIAL_TOKENS_LEFT` when the flow sets `limits.task_tokens`. Stages use them; the core still holds no model or language knowledge.
8. **Token brake.** `limits.task_tokens` is compared with the sum of the `usage.tokens_in + tokens_out` the stages report (self-reported). The runner only counts.

## Consequences & Trade-Offs
- Differs from 0.7.0: the smoke check is an ordinary stage in the loop, so a failing smoke check reaches the agent in the next round instead of an extra turn inside the same iteration.
- `max_rounds` replaces `max_iters`; exit code 6 (stall) and 7 (infrastructure) map from `max_rounds`/`token_cap`/`task_timeout` and `stage_error`.

## Revisit When
A flow needs a loop around a group in setup or finish, nested loops, or a decision by more than one stage.
