# ADR-0015: Access Is Listed in the Flow, Enforced by the Runner, and Shown Before the Run

- **Status:** Proposed (accepted when the 1.0 branch is merged)
- **Date:** 2026-12-28
- **Enforced by:** `test_a_stage_cannot_read_or_write_outside_its_lists`, `test_the_plan_warns_about_unenforced_scopes_and_what_the_environment_reports`, `test_mounts_are_exactly_the_listed_folders`, `test_nothing_runs_until_the_plan_is_confirmed`.
- **Design record:** [RFC-0004](../design/0004-flow-runner-and-stage-model.md), section 4 (rule 1); walk-through in [scenarios](../scenarios.md).

## Context
Hidden tests only work if the agent cannot read them. Today this holds for the agent's path-jailed file tools, but code running in a gate subprocess is not OS-sandboxed ([architecture, section 4](../architecture.md#8-access-and-isolation)). In a generic flow the guarantee cannot depend on "the gate comes after the agent", and a stage must not be able to grant itself access. The runner must also know nothing about what a stage is (agent, gate, judge).

## Decision
1. **One workspace per run.** All paths are relative to its root. Suite data (tasks, prompts, hidden files) is placed in the workspace at declared paths before the first task. The workspace persists across tasks, so task 2 continues from task 1's files; a fork starts from a copy of the workspace as it was at the end of a task.
2. **The flow lists, per stage, `read` and `write`:** lists of folders (relative paths) the stage may read or may write. A write path is also readable. Stage files grant no access. Example: `agent` reads `task.md`, `prompts` and writes `src`; `tests` reads `src`, `scenarios` and writes `build`.
3. **Results are kept by the runner.** Each attempt's result folder is chosen by the runner at run time, outside the workspace, so it can track results and pass them on. The stage writes `result.json` to `/result`. A stage that lists `results: [other-stage]` receives that stage's latest result, read only, at `/results/<stage>/`.
4. **Mechanical enforcement.** The runner exposes only the listed paths to the stage, at the same relative paths under `/workspace` (read paths read only, write paths writable), plus `/result` and the listed `/results/...`. Everything else is absent. Each environment declares what it can enforce (a container: reads and writes; the host: nothing). Network and other settings are the environment's own, in the stage's `run` block. `validate` compares each stage's scope with its environment and refuses a scope that cannot be enforced.
5. **Explicit opt-out.** A stage may list `unenforced: [read, write]`. It is printed in the plan, and the run log and the report record it. Machines without a container engine stay usable without hiding the weaker guarantee. **The host environment does not enforce anything.** It only warns, and the plan proposes a container environment; the host is for trusted, harmless stages only.
6. **Validated paths:** relative only; no `..`, no absolute paths, no symlink that leaves the workspace; `results` names earlier stages; stage names are unique slugs (an error otherwise); an optional `title` is for display.
7. **Always compiled and shown before running.** The runner compiles the flow and prints, for every stage, which paths it can read and write, which results it receives, its environment, what the environment says about the stage (for a container: its network and the names passed from the host), and every warning (host stages, `unenforced`, an open network). A run does not start until the user confirms. Confirmation is recorded against the frozen hash, so a resume of the same hash does not ask again and a changed hash asks again. Running without a person present needs an explicit way to say "this plan is confirmed" (a new CLI flag, which needs separate approval).
8. **The runner knows no roles.** It enforces the lists and treats every stage the same. It does not know which data is secret or which stage is an agent.

```
 PLAN  orders-go / arm: plain / hash 9f3a1c5e

 path          agent    tests    report
 task.md       read     -        -
 prompts/      read     -        -
 scenarios/    -        read     -
 src/          write    read     read
 build/        -        write    -
 report/       -        -        write
 results from  -        -        agent, tests

 stage    environment   takes from host
 agent    agent-image   net:bridge  MODEL_API_KEY
 tests    go-image      net:none    -
 report   report-image  net:none    -
 warnings: none                                  Continue? [y/N]
```

## Consequences & Trade-Offs
- **Pros:** access lives in one place a reviewer can read; one matrix shows who can touch what; no copies and no renaming; the same relative paths in every stage; the user sees it before money is spent.
- **Cons:** the flow file is longer (blueprints hide the typing); the runner needs workspace snapshots at the end of each task (for forks and retries).
- **Open (decided in the walking skeleton):** how a retry restores the paths a failed attempt may have changed.
- **Invariants touched:** INV-07 is re-expressed as this rule.

## Revisit When
Another environment type can enforce a stronger or different scope.
