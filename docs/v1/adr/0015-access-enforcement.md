# ADR-0015: Access Is Wired in the Flow, Enforced by Folders, and Shown Before the Run

- **Status:** Proposed
- **Date:** 2026-12-28
- **Enforced by:** planned: validation tests for the wiring rules, a test that a stage cannot see anything that was not mounted for it, an environment-capability test, a test that `unenforced` is printed and recorded, and a test that a run does not start without a confirmed plan.
- **Design record:** [RFC-0004](../../design/0004-flow-runner-and-stage-model.md), section 4 (rule 1).

## Context
Hidden tests only work if the agent cannot read them. Today this holds for the agent's path-jailed file tools, but code running in a gate subprocess is not OS-sandboxed ([architecture, section 4](../../architecture.md#4-isolation-blind-delivery-feedback-channel--threat-model)). In a generic flow the guarantee cannot depend on "the gate comes after the agent", and a stage must not be able to grant itself access.

## Decision
1. **Every stage has exactly three folders, named from its unique name:** `<stage>-read` (read only), `<stage>-write` (what it produces or changes) and `<stage>-result` (its `result.json`). Inside the stage they appear as `/read`, `/write` and `/result`. Stage names are unique slugs (an error otherwise), so folder names never collide. An optional `title` is for display only.
2. **The flow wires everything, explicitly.** Each stage entry in the flow lists the sources whose folders are passed into its `read` folder: another stage (its `write` folder), `<stage>.result` (its result folder), or suite data by name. Inside `/read` each source is a subfolder named after it. The flow sees only names, never contents.
3. **Stage files grant nothing.** A stage file says what to run and where; it has no access lists. A stage cannot give itself more access, and editing a stage file cannot leak the hidden tests, because only the flow (frozen with the suite) wires them. An arm that adds a stage adds its wiring in the treatment, and the report shows it.
4. **Mechanical enforcement.** The runner mounts exactly those three folders and nothing else. Each environment declares what it can enforce (a container: reads, writes, network; the host: nothing). `validate` compares each stage's scope with its environment and refuses a scope that cannot be enforced.
5. **Explicit opt-out.** A stage may list `unenforced: [read, write, network]`. It is printed in the plan, and the run log and the report record it. This keeps machines without a container engine usable without hiding the weaker guarantee.
6. **Wiring is validated:** every source exists and comes earlier in the flow; nothing is wired twice into the same name; suite data is wired only where the flow says.
7. **The plan is shown and confirmed before the run.** When the runner reads the flow it renders the data flow for the user (see the example), with its hash and every warning (host stages, `unenforced`, an open network, names passed from the host environment), and waits for confirmation. Confirmation is recorded against the frozen hash, so a resume of the same hash does not ask again; a changed hash asks again. Running without a person present needs an explicit way to say "this plan is confirmed" (a new CLI flag, which needs separate approval).

```
 PLAN  orders-go / arm: plain / hash 9f3a1c5e
 task:
   write        container agent-image   read: task, prompts                        network: bridge
   build-check  container go-image      read: write
   acceptance   container go-image      read: write, scenarios                     network: none
   report       container report-image  read: build-check.result, acceptance.result
 data flow:  task,prompts -> write -> build-check -> report
                                  \-> acceptance -> report      scenarios -> acceptance only (as wired)
 warnings:   none          Continue? [y/N]
```

## Consequences & Trade-Offs
- **Pros:** blind delivery no longer depends on flow shape; access is in one place a reviewer can read; the user sees what will run before money is spent; one rule instead of two sides.
- **Cons:** the flow file is longer (blueprints hide the typing); a stage cannot take more than the three folders, so a stage that wants several differently named outputs writes subfolders inside `write`.
- **Invariants touched:** INV-07 is re-expressed as this rule.

## Revisit When
Another environment type can enforce a stronger or different scope, or a stage needs more than three folders.
