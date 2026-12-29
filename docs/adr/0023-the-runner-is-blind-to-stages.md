# ADR-0023: The Runner Is Blind to Stages and Their Settings

- **Status:** Proposed (accepted when the 1.0 branch is merged)
- **Date:** 2026-12-29
- **Enforced by:** `tests/flow/test_flow_architecture.py` (`test_the_tool_names_no_stage_and_no_stage_purpose`, `test_the_command_line_has_no_flag_that_changes_a_stage`), `tests/flowio/test_flowio_cli_e2e.py` (arms come from folders).
- **Refines:** [ADR-0013](0013-flow-runner-and-stage-model.md), [ADR-0018](0018-arms-and-freeze.md).

## Context
The first 1.0 draft kept a layer of command-line flags (`--model`, `--base-url`, `--api-key-env`, `--price-*`, `--context`, `--agent`, `--stub-script`) and a small set of stage-name constants (`agent`, `gate`) in the I/O layer. The report read the cost from "the agent stage" and the loop result from "the gate stage". Someone who names their stages differently, or whose flow has no model at all, would get a runner that quietly does nothing for those flags and a report with holes. The words "agent" and "gate" are a blueprint's vocabulary, not the tool's.

## Decision
1. **The runner knows a flow, not a purpose.** It runs the stages a flow lists, in order, with the access the flow gives each, loops where the flow says `loop`, and stops. It has no idea which stage writes code, which judges, or whether a model exists. What a stage is for lives in its own definition (its file, its command, its environment variables).
2. **No flag changes a stage.** The `run` command has no model, endpoint, key, price, context or stub flag. What differs between arms is a **treatment folder** (a `treatment.yaml` plus the files it brings), given with `--treatment <folder>` or shipped by the suite in `treatments/<arm>/`, and frozen with the arm. Limits that belong to the runner's own mechanisms stay as flags: `--max-rounds` (the loop), `--max-task-tokens` (the brake), `--tasks` (a slice).
3. **Secrets are named by the stage, not by a flag.** A stage file lists the host variables it takes (`pass_env`); the runner passes exactly those, by the same names. The value is never written to a file or to a command line.
4. **The report is built from the record.** Each stage record says whether its stage `decides` a loop (set by the runner from the flow). The report sums the usage that any stage reports and shows how the deciding stage ended. It does not look for a stage by name.
5. **Tools that know a blueprint live in the blueprint.** The 0.x suite converter is a script in the blueprint (`tools/migrate_0x_suite.py`), not a command. Treatment templates (model, endpoint, prices) are files in the blueprint.
6. **Hints are data.** A container environment may carry `how_to_get` (text shown when its image is missing), so the error names the build step without the tool knowing any build command.

## Consequences & Trade-Offs
- A flow of any shape (no model, many models, a judge stage, another language) runs, reports and compares arms with no change to the tool.
- Typing a model name on the command line is gone. Setting a model is editing a small file, which is also what gets frozen and recorded, so a run can always be explained from its arm.
- A stage that declares a key (`pass_env`) needs that variable set even when the arm does not use it (the stub arm). The shell sets any value. A treatment field to drop `pass_env` would remove this; it needs a new treatment version.
- The test scans the runner's Python source for stage-purpose words, so a future change cannot slip a name back in.

## Revisit When
- Two blueprints need the same convenience (for example a shared treatment generator); it would then be a separate tool that writes treatment folders, never a flag of `run`.
