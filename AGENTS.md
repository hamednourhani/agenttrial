# Agent and Contributor Instructions (`agenttrial`)

This file is for **developing `agenttrial`**. If you are **using `agenttrial`** (running experiments, writing suites, reading results), read [docs/agents/using-agenttrial.md](docs/agents/using-agenttrial.md) instead. `CLAUDE.md` is a symlink to this file. Folders with their own rules (`src/agenttrial/flow/`, `src/agenttrial/flowio/`, `tests/`) carry a short `AGENTS.md` (+ `CLAUDE.md` symlink) that adds to this one.

## Toolchain

Python `>= 3.11`, managed with `uv`: `uv sync` · `scripts/check.sh` (single DoD gate) · `uv run agenttrial validate examples/minimal`.
**Freeze policy:** released schemas are frozen (snapshot: `tests/schemas/schema_hashes.json`). A breaking change needs an ADR and a new schema version file.

## Invariants

Governance model: [ADR-0010](docs/adr/0010-invariant-governance-and-gatekeeper.md). Each invariant names its reason, what enforces it, and where the thing belongs instead. "Gatekeeper" means the pre-PR review in [.claude/skills/gatekeep/SKILL.md](.claude/skills/gatekeep/SKILL.md); it covers what no test can check yet.

- **INV-01 Black-box gating only.** A gate stage judges cumulative external behavior with hidden scenarios, never internal structure ([ADR-0001](docs/adr/0001-pure-runner-and-separate-suites.md)). *Enforced by:* gatekeeper. *Instead:* structural signals go to a non-gating metrics stage.
- **INV-02 Dependency direction.** `src/agenttrial/flow/` imports only the standard library and itself; `flowio/` may add `flow/` and, in `yamlio.py` only, PyYAML; nothing in `flow/` imports `flowio/` ([ADR-0013](docs/adr/0013-flow-runner-and-stage-model.md), [ADR-0020](docs/adr/0020-yaml-schemas-and-multi-file-suites.md)). *Enforced by:* `import-linter`, `test_flow_imports_only_the_standard_library_and_itself`, `test_flow_does_not_reach_into_the_rest_of_agenttrial`, `test_only_the_io_layer_imports_the_flow_package`, `test_layers_only_point_downwards`, `test_flowio_uses_only_stdlib_pyyaml_and_the_new_packages`, `test_only_the_loader_touches_yaml`. *Instead:* put code that touches the outside world (files, YAML, containers) in `flowio/`.
- **INV-03 The core is stage-, vendor-, engine- and language-agnostic.** The flow runner knows stage names, folders and statuses from the flow files, nothing else: no adapter, provider, container engine or language names ([ADR-0013](docs/adr/0013-flow-runner-and-stage-model.md), [ADR-0017](docs/adr/0017-environments-containers-and-requirements.md)). *Enforced by:* `test_the_tool_names_no_stage_and_no_stage_purpose`, `test_the_command_line_has_no_flag_that_changes_a_stage` ([ADR-0023](docs/adr/0023-the-runner-is-blind-to-stages.md): the runner is blind, a stage's purpose and settings live in its own definition, never in a flag or a constant), `test_no_adapter_vendor_or_tool_names_in_the_flow`, `test_the_runner_only_talks_to_environments_through_the_contract`, `test_environment_components_implement_the_contract`. *Instead:* a stage file or program in a blueprint, a treatment folder for what differs between arms, or an environment in `flowio/`.
- **INV-04 The runner is blind.** It reads only the status of the stage that `decides` a loop; it never judges pass or fail of anything else and never edits what a stage wrote ([ADR-0013](docs/adr/0013-flow-runner-and-stage-model.md), [ADR-0022](docs/adr/0022-loops-deciding-stage-and-stalls.md)). *Enforced by:* `test_the_runner_is_blind_it_never_names_pass_or_fail`, `test_the_runner_is_blind_and_records_everything_verbatim`. *Instead:* a stage decides and reports a status.
- **INV-05 Schema-first and versioned.** Every suite file is a kind with a version and is checked against `schemas/<kind>.schema.yaml`; a released schema is never edited ([ADR-0002](docs/adr/0002-versioned-schemas-and-in-memory-upcaster.md), [ADR-0020](docs/adr/0020-yaml-schemas-and-multi-file-suites.md)). Runs of an older major line are recognized, named and refused, never misread ([ADR-0021](docs/adr/0021-release-1-0-0-and-deprecation.md)). *Enforced by:* `test_schema_hashes_match_snapshot`, `test_every_v1_schema_has_an_owner_in_the_skeleton`, `test_example_files_match_their_yaml_schemas`, `test_an_experiment_from_the_0x_line_is_recognized_named_and_refused`. *Instead:* a new version file, an ADR, and the snapshot in the same PR.
- **INV-06 Frozen arms.** An arm (the flow plus one treatment) is frozen and hashed when it is created; a run starts only from the frozen snapshot, and a changed suite or arm cannot resume ([ADR-0018](docs/adr/0018-arms-and-freeze.md), [ADR-0003](docs/adr/0003-snapshot-first-experiments-and-treatment-neutral-suites.md)). *Enforced by:* `test_a_treatment_never_changes_after_the_arm_exists`, `test_a_changed_flow_cannot_resume`, `test_the_same_command_again_resumes_and_a_changed_suite_is_refused`. *Instead:* a new arm.
- **INV-07 Access is listed and enforced.** A stage sees only the folders the flow lists for it; hidden suite data is never in the workspace git; the environment enforces it and the plan is shown and confirmed before a run ([ADR-0015](docs/adr/0015-access-enforcement.md)). *Enforced by:* `test_a_stage_cannot_read_or_write_outside_its_lists`, `test_a_stage_gets_only_the_results_the_flow_lists`, `test_mounts_are_exactly_the_listed_folders`, `test_suite_data_is_never_in_git_and_snapshots_track_only_write_folders`, `test_a_real_container_sees_only_its_folders_and_cannot_use_the_network`, `test_nothing_runs_until_the_plan_is_confirmed`. *Instead:* list the folder in the flow, or mark the stage `unenforced` on purpose (it is shown as a warning).
- **INV-08 Zero local paths or secrets in outputs.** Everything the runner records is scrubbed, and a finding names its kind, never the value ([ADR-0016](docs/adr/0016-recording-rules.md)). *Enforced by:* `test_secrets_and_local_paths_are_scrubbed_and_findings_carry_no_values`, `test_secret_values_never_appear_in_the_command_line`, `test_a_planted_canary_is_found_when_it_leaks`, `test_scrubbing_findings_are_tested_through_their_kinds`. *Instead:* pass a secret by name (`-e NAME`), never by value.
- **INV-09 Honest, unjudged reporting.** Nulls, negatives, stalls and infrastructure errors are recorded verbatim, with no averaging or labels. "done" means the runner finished, not that the work was good. *Enforced by:* gatekeeper. *Instead:* put interpretation in the analysis, not in the recorder.
- **INV-10 No silent degradation.** Every problem is a named check code, declared, raised and asserted by a test; a bad stage result is an infrastructure error, not a task failure ([ADR-0006](docs/adr/0006-operator-observability-and-no-silent-degradation.md), [ADR-0019](docs/adr/0019-runner-state-retries-and-brakes.md)). *Enforced by:* `test_every_code_in_the_source_is_declared_and_every_declared_code_is_used`, `test_every_check_code_is_asserted_by_a_test_that_is_not_this_file`, `test_bad_results_are_infrastructure_errors_not_task_failures`, `test_no_checks_are_silenced`, `ruff`, `BLE001`, `S110`, `S112`, `TRY`.
- **INV-11 Nothing private in the repo.** No secrets, local paths, personal info, or private terms in any tracked file. *Enforced by:* `tests/repo/test_hygiene_and_denylist.py` (with the local, gitignored `.private-denylist`).
- **INV-12 Minimal runtime dependencies.** The package depends on PyYAML only; a stage program's libraries live in its image, pinned in the blueprint. *Enforced by:* `test_runtime_dependencies_match_allowlist` (`tests/allowed_deps.txt`).
- **INV-13 Docs, skills, and changelog move with the code.** User-visible changes update `docs/`, `README.md`, `.claude/skills/`, and `CHANGELOG.md` in the same PR. *Enforced by:* `tests/docs/test_docs_integrity.py` (links, anchors, CLI commands), `tests/architecture/test_doc_facts.py` (ADR index and ranges, skill list, schema count, CLI reference), gatekeeper (the rest).

## Working Agreement

- Keep PRs small and focused; cover every change with tests in the same PR. The flow runner is tested end to end with host-environment suites in `tests/flowio/`; container behavior is tested with a real engine in `tests/flowio/test_flowio_container.py`. Run an end-to-end check by hand (`docker/build.sh`, then the stub run in the [quick start](docs/guides/quickstart.md)) for any change to a blueprint or an image.
- **Before opening a PR, run the gatekeeper** ([.claude/skills/gatekeep/SKILL.md](.claude/skills/gatekeep/SKILL.md)). In Claude Code a hook blocks PR creation until it has passed on the current commit.
- **Stop and ask** before: adding environments, CLI commands or skills; changing a schema or an invariant; editing snapshots or baselines; adding `noqa`, `type: ignore`, `skip`, or `xfail`. Current skills: `suite-design`, `run-experiment` (for users), `gatekeep` (for contributors).
- When a check fails, fix the code, not the check.
- **Precedence on conflict:** accepted ADR -> `docs/reference/` -> `docs/guides/`.
- **Design proposals are not rules:** `docs/design/` holds draft and historical RFCs. Follow only accepted ADRs and `docs/reference/`.
- Stdlib `logging` only; no `print` outside CLI output (`ruff` `T20`); no swallowed exceptions.
- Commit messages and PR descriptions are plain: no attribution trailers, and a PR description ends after the verification section.

## Enforcement & Definition of Done

Run **`scripts/check.sh`** (must exit `0`): `ruff`, `pyright`, `import-linter`, `validate examples/minimal`, `pytest`. Then run the gatekeeper. CI runs `scripts/check.sh` plus `pip-audit` and CodeQL.

## Doc Routing Table

| Task Trigger | Read First |
| --- | --- |
| Editing the runner (`src/agenttrial/flow/`) | [docs/architecture.md](docs/architecture.md), [ADR-0013](docs/adr/0013-flow-runner-and-stage-model.md) |
| Editing the io layer, containers or the CLI | [docs/reference/cli.md](docs/reference/cli.md), [ADR-0017](docs/adr/0017-environments-containers-and-requirements.md) |
| Adding or editing schemas | [schemas/README.md](schemas/README.md), [ADR-0020](docs/adr/0020-yaml-schemas-and-multi-file-suites.md) |
| Changing a blueprint or an image | [blueprints/longitudinal-python/README.md](blueprints/longitudinal-python/README.md), [docker/README.md](docker/README.md) |
| Changing logs, check codes, statuses or exit codes | [docs/reference/observability.md](docs/reference/observability.md) |
| Checking terminology | [docs/GLOSSARY.md](docs/GLOSSARY.md) |
| Changing the user skills (`.claude/skills/`) | [.claude/skills/suite-design/SKILL.md](.claude/skills/suite-design/SKILL.md), [.claude/skills/run-experiment/SKILL.md](.claude/skills/run-experiment/SKILL.md) |
| Opening a PR or cutting a release | [.claude/skills/gatekeep/SKILL.md](.claude/skills/gatekeep/SKILL.md) |
| Changing a schema major version or an invariant | [docs/adr/README.md](docs/adr/README.md) (append-only ADR first) |
