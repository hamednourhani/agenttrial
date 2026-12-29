# Task Splitting: turning a domain into blind, incremental tasks

Read at step 3. Everything here is a **starting heuristic**; adjust with the user. The hard rules (blind delivery, one-to-one task and scenario files, natural sort order, no future leakage) are in [docs/guides/suite-authoring.md](../../../../docs/guides/suite-authoring.md).

## 1. What a task is

One business capability, stated as an observable contract. The agent sees only the task prompt, the standing brief, and the arm's context. It never sees the scenarios.

A good task prompt:
- 150 to 400 words.
- States what must work, with at least one concrete request and response example.
- Names the error codes for invalid input and the exact types of numeric fields.
- Says nothing about how to implement it or how to structure the code.
- Never mentions a later task.

## 2. Progression (adapt to the domain)

| Phase | Share (rough) | Purpose | Example shapes |
| --- | --- | --- | --- |
| Foundation | first 10 to 15 percent | Entities, validation, the response envelope | register entities, get by id |
| Additive features | about 40 percent | New operations that mostly add code | create, update, list, convert |
| Cross-entity rules | about 20 percent | Rules that connect earlier entities | limits shared across entities, state transitions |
| Reversals | a few tasks after the system has some weight | An earlier rule intentionally changes | the later scenario lists `supersedes` for the retired one |
| Cross-cutting changes | a few, late | A change that touches many places | a new unit or currency everywhere, an audit trail, idempotent replays |
| Scale or budget | optional, one | Volume or a performance budget | `repeat` plus `max_duration_ms` (see scenario guidance) |

The late cross-cutting tasks are where structural differences between arms tend to show; they are also the most expensive. Keep at least one if the question is about extension cost.

## 3. Size

- **Pilot slice:** 5 to 8 tasks. Always do this first (run-experiment skill, pilot stage).
- **Full experiment:** commonly 15 to 40 tasks.
- Each added task costs more than the previous one, because the code is larger.
- If the budget is tight, shorten the suite rather than the replicates.

## 4. Calibration

- Write the **reference implementation task by task** (step 6). If one task needs a very large change to the reference, it is too big: split it.
- If the reference passes a task trivially and the scenarios barely exercise anything, it is too small or the scenarios are weak.
- Aim for tasks a competent agent can finish within the default `--max-rounds` (10 in the blueprint); otherwise stalls will measure the limit, not the setup.
- Avoid tasks whose solution depends on information not stated in the brief or the task.

## 5. Scenario density

- 2 to 6 scenarios per task.
- At least one scenario per task should exercise **earlier behavior** in combination with the new one; this is what detects regressions in later tasks.
- Cover the happy path, a validation error with its error code, a boundary, and (where relevant) an idempotent repeat.

## 6. Standing brief

Shared by every arm, so it must stay neutral:
- The public interface: operation names, request fields and types, response `data`, error codes.
- The domain vocabulary.
- Nothing about architecture, file layout, testing style, or process. Those are treatments.

## 7. Presenting the plan to the user

Show a table first, then ask for edits:

```text
id        title                         contract (one line)                          depends on
task_01   Register entities             create and fetch A and B; reject duplicates   -
task_02   ...
```

Mark which tasks are the pilot slice and which are reversals or cross-cutting.

## Crunching source material (do this for the user)

When the user points to documents, a spec, facts, or code, read it and do the extraction yourself:
1. List **entities**, **operations**, **rules**, **invariants**, and **edge cases** (invalid input, duplicates, limits).
2. Turn each operation into a `handle(request)` request and response, with exact error codes.
3. Turn each rule into at least one scenario; keep one scenario per rule so a failure names the rule.
4. Group rules into tasks: one capability per task, foundations first. A single fact or capability question needs one task.
5. Keep a **coverage table** (rule, task, scenario) in `EXPERIMENT.md` and a one-line plain explanation per task. Show only a short summary in chat; give the table on request.
6. For fact questions (does context help the agent know X), use one-word exact-match answers so grading is strict, and invent facts the model cannot have memorized unless the user wants a memory test.

