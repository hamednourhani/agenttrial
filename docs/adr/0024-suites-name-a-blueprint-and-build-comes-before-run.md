# ADR-0024: Suites Name a Blueprint, and Build Comes Before Run

- **Status:** Proposed (accepted when the 1.0 branch is merged)
- **Date:** 2026-12-29
- **Enforced by:** `tests/flow/test_flow_compile.py` (`test_every_compile_check_has_a_case`, `test_the_flow_and_the_task_file_come_from_the_blueprint_not_the_suite`, `test_a_missing_need_names_the_need_and_the_reason_and_how_to_fix_it`, `test_a_blueprint_with_a_bad_shape_is_refused_with_every_problem`), `tests/flowio/test_flowio_build.py` (`test_a_suite_that_still_carries_its_own_flow_is_refused_and_told_where_it_goes`, `test_build_shows_every_step_then_the_plan_and_the_next_command`, `test_building_twice_is_the_same_and_says_so`, `test_run_refuses_an_experiment_or_an_arm_that_was_not_built_and_names_the_command`, `test_a_built_experiment_runs_from_its_snapshot_alone`, `test_the_snapshot_holds_the_suite_and_a_copy_of_the_whole_blueprint`, `test_a_snapshot_changed_after_the_build_is_refused`, `test_the_starter_blueprint_builds_and_runs_end_to_end_with_no_docker_and_no_key`), `tests/flowio/test_flowio_cli_e2e.py` (`test_a_changed_blueprint_is_refused_like_a_changed_suite`, `test_an_experiment_from_the_0x_line_is_recognized_named_and_refused`), `tests/docs/test_quickstart_files.py` (`test_the_quickstart_shows_every_starter_file_exactly`).
- **Refines:** [ADR-0003](0003-snapshot-first-experiments-and-treatment-neutral-suites.md), [ADR-0013](0013-flow-runner-and-stage-model.md), [ADR-0018](0018-arms-and-freeze.md), [ADR-0023](0023-the-runner-is-blind-to-stages.md).

## Context
The first 1.0 draft put the flow, the stage files and the environment files inside the suite, next to the tasks and the hidden checks. A suite then described both what is tested and how it runs, so the same flow was copied into every suite, a change of flow meant editing every suite, and the ready-made flows lived inside the tool repository. `run` also created the experiment on first use, so a missing image or a bad suite surfaced only when a run was already starting.

## Decision
1. **A suite holds the content only:** tasks, hidden checks, a brief, arms, and the **name of its blueprint**. It holds no flow, stage or environment (a suite folder that has them is refused with a message saying they belong to the blueprint).
2. **A blueprint holds how it runs:** a folder with a `blueprint.yaml` (its default flow, where the task text goes, and `needs`: the workspace names a suite must supply, each with a reason), plus the flow, stage and environment files, the programs the stages run, and the Dockerfiles. A blueprint is self-contained; blueprints do not share files. The runner stays blind to what a stage is (ADR-0023).
3. **Blueprints live outside the tool.** The ready-made ones are in their own repository (`agenttrial-blueprints`) and are not part of the wheel. The tool keeps one dummy blueprint, `blueprints/starter` (host environment, standard-library programs), so that tests, smoke checks and a first run need nothing else. Its files are shown in the quick start.
4. **`build` comes before `run`.** `agenttrial build --suite S --blueprint B ...` (B is the root folder of one blueprint; no search path) reads both, compiles them together, freezes a snapshot of the suite and of the whole blueprint (`snapshot/blueprint/`), creates the arm, asks each environment to prepare (a container builds its image from the blueprint) and checks the machine. It prints each step, what failed and the next command. It creates nothing until read and check pass, is repeatable on the same inputs, and refuses changed inputs (exit 5). `run` reads only the frozen experiment and refuses an experiment or arm that was not built (exit 4, naming the build command).
5. **No version, no commit hash, no image digest of a blueprint is recorded.** The snapshot is the record. An image is rebuilt from the snapshot's Dockerfile on any machine; a rebuilt image may differ slightly, and the docs say so. The tool's own version stays in provenance.
6. **The snapshot stays readable** by the version that wrote it; a frozen experiment from this release is part of the compatibility tests.

## Consequences & Trade-Offs
- One flow serves many suites; a suite is short and says only what is tested. A new language is a new blueprint, not a change to the tool.
- A user needs two folders (a suite and a blueprint) and one more command. `build` and the docs hide this: every example shows `build` right before `run`, and the quick start works with the files shown inline.
- `validate` checks paths and names against the blueprint's `needs`; the content of those paths is checked by the gate at run time, not by the tool.
- An experiment is a self-contained folder: the suite and blueprint folders may be deleted after `build`.

## Revisit When
- Two blueprints need to share files (a shared folder would then be a decision of its own), or a way to pin images by digest is needed for exact replays.
