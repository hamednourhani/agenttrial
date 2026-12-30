# ADR-0013: Flow Runner and Stage Model

- **Status:** Proposed (accepted when the 1.0 branch is merged)
- **Date:** 2026-12-28
- **Enforced by:** `test_no_adapter_vendor_or_tool_names_in_the_flow`, `test_the_runner_only_talks_to_environments_through_the_contract`, `test_two_tasks_run_end_to_end`, `test_every_v1_schema_has_an_owner_in_the_skeleton`.
- **Design record:** [RFC-0004](../design/0004-flow-runner-and-stage-model.md), sections 3.1 to 3.8.

## Context
The engine runs a fixed loop (agent, smoke check, gate, metrics) and the five role protocols (`Workspace`, `Agent`, `SmokeCheck`, `Gate`, `Metrics`) are baked into it. We cannot add a stage before the agent, an LLM judge, a database write or a custom report without changing core, and we cannot run an experiment where no hidden test decides.

## Decision
1. **A flow is an ordered list of stage names** in three phases: `setup` (once), `task` (for every task), `finish` (once), plus, for each stage, the workspace folders it may read and write. The runner knows only names and paths. It does not know what a gate, a judge or an agent is.
2. **A stage is a YAML file that describes itself:** what to run and where ([ADR-0014](0014-stage-interface-and-configuration.md)). It grants itself no access; the flow lists which workspace folders each stage may read and write ([ADR-0015](0015-access-enforcement.md)). "Gate", "smoke check", "judge" and "report" are not kinds or types; they are just stages. The report is an ordinary stage and can be turned off.
3. **Generic kinds** with one envelope (`kind`, `version`, `name`, `spec`): `Suite`, `Flow`, `Stage`, `Environment`, `Treatment` ([ADR-0020](0020-yaml-schemas-and-multi-file-suites.md)). Core checks the envelope; the component that owns `spec` checks the inside (it validates its own spec).
4. **Phase 1 runner is blind.** Every stage runs once, in order, for every task. Results are recorded verbatim and never interpreted. There are no deciding stages and no loops. Phase 2 adds a deciding stage and loops with feedback; both are additive and arrive before the merge, so nothing is released half-defined.
5. **The five role protocols are removed in 1.0.0.** The new contract surface is the `Environment` contract in [ADR-0017](0017-environments-containers-and-requirements.md). Today's loop becomes the default flow, shipped as a blueprint.

## Consequences & Trade-Offs
- **Pros:** any stage is a file, with no code and no registry entry; new languages, judges and reports need no core change; the runner stays small and easy to test with stubs.
- **Cons:** a large rewrite of the engine; the features that live in the engine today (token and step caps, session handling, feedback formatting, smoke retries) must be re-expressed as stages, stage attributes or brakes; INV-01 is restated (below).
- **Invariants touched:** INV-01 becomes "the stage that decides a task gates on external behavior" (phase 2); INV-03 is strengthened (core knows only names); INV-04 changes because the protocols are replaced.

## Revisit When
Phase 2 designs the deciding stage and loops; if a second runtime for stages (besides host and container) is needed.
