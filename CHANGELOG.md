# Changelog

All notable changes to `agenttrial` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- The README lists both families of ready-made blueprints (coding and bench) instead of only the four languages.

## [1.0.3] - 2026-12-30

The last relative link in the README works on PyPI, and the README header has four more badges (last commit, Ruff, Pyright, docs).

### Fixed

- **The license badge in the README linked to `LICENSE` relatively.** 1.0.2 fixed the other links on the PyPI page but missed this one, because the badge is an image inside a link and the README test only matched links without an image inside. The link is absolute now, and the test looks at every link target, including those around images.

## [1.0.2] - 2026-12-30

The README links work on PyPI. No code change: the only difference from 1.0.1 is the README (and its test), which PyPI shows on the project page.

### Fixed

- **The README links work on PyPI.** PyPI shows the README as it is and does not resolve relative links, so every link in it (quick start, how-to pages, license, changelog) led to a 404 there. They are now absolute links to `main` on GitHub, and a test fails if a relative link comes back or a target is missing.

## [1.0.1] - 2026-12-30

Progress lines and a better `status`; no schema or flow change, runs of 1.0.0 stay readable.

### Changed

- **`agenttrial status` says where a run is.** `stub:run-01 finished, 2 of 2 tasks done`, or `a:run-01 running task_03 (loop-1 try 2), 2 of 23 tasks done`. Before it printed only the state and a count (`partial 11 unit(s)`). `--json` gains `tasks_total`, `task` and `tries`.
- **Fewer false "secret" findings on ordinary code.** The key-prefix shape needs a real prefix separator (`sk-`, `sk_`, `ghp_`, `xoxb-`, `AKIA` with 16 more characters, and so on), so identifiers such as `skipWhitespace` or `skuOrderRulesResult` are no longer reported; the `assignment` shape skips an unquoted lowercase-or-camelCase value without a digit (`IdempotencyKey: idempotencyKey`) but still hides quoted values, values with a digit and `NAME=value` lines of upper-case variable names.

### Removed

- A branch in `flowio/running.py` for a check code (`PASS_ENV_UNSET`) that nothing raises.

### Fixed

- **`run` printed no progress.** The docs promised a progress line per finished task, but the command printed only the plan and the last line, so a long run looked silent until it ended. It now prints, on standard error, a line for every stage that ends and one for every finished task ([what you see while it runs](docs/reference/observability.md#2-what-you-see-while-it-runs)).
- **Docs, after an outside review of 1.0.0:** a stage `error` inside a loop is exit `7` (infrastructure error), not `6`; `--max-tries` replaces the limit of every loop, nested ones too (up to N x N turns); `--tasks` accepts one task id and its start and end rules are listed; `max_duration_ms` belongs to a scenario, not a step; `run_hook` and `INVARIANT_HOOK` work only in the Python blueprint; whole numbers must be written without a decimal point in non-Python programs; the report has no `cost` column when no stage reported cost; `scenarios.md` no longer claims digest pinning or inherited-task rows; `record.jsonl` lists the `forked` event and the `unenforced` field; a `--tasks` range never runs the `finish` steps of a flow, even when it ends at the last task.

## [1.0.0] - 2026-12-30

The flow runner replaces the 0.x engine. Runs and suites made with 0.x are not readable by 1.0 (see the two BREAKING entries below); open them with 0.7.x.

### Changed
- **Documentation reorganized by purpose.** New pages to get started ([install](docs/start/install.md), [quick start](docs/start/quickstart.md)), task pages in [docs/how-to/](docs/README.md#how-to-guides) (run an experiment, compare setups, resume, fork, read the results, design a suite, make a blueprint, use an AI assistant), and reference pages with an example for every command and flag ([commands](docs/reference/cli.md)) and every file kind ([files](docs/reference/files.md)). The README shows what the tool does and links to each page; install steps moved to the install page. `docs/guides/` is gone: its pages moved to `docs/start/`, `docs/how-to/` and `docs/concepts/`. Stale facts were fixed on the way (the check code list now matches the source, the suite guide no longer describes the 0.x layout).
- **Folders are mounted with `--mount type=bind,...`**, so a `:` in a folder path no longer breaks the mount. A folder path with a comma or a quote cannot be written in that form: the stage ends as a crash with a message that names the problem (no wrong mount).
- **Short secrets are hidden when the variable name says so.** A shell value of 6 or more characters is hidden when its variable name contains `key`, `token`, `secret` or `passw`; other values still need 16 characters.

- **BREAKING: the flow runner replaces the engine.** The flow is data: suite, flow, stage, environment and treatment files in YAML ([ADR-0013](docs/adr/0013-flow-runner-and-stage-model.md) to [ADR-0022](docs/adr/0022-loops-deciding-stage-and-stalls.md)). "Agent", "smoke check", "gate" and "metrics" are now stages of a flow, not roles of the engine. The `agenttrial` command is the new CLI: `validate`, `inspect`, `run`, `status`, `report`. The old commands `adapters`, `schemas` and `guide`, the old flags such as `--experiment-id` (now `--experiment`, with `--runs-root` required), the five role protocols, the adapter registry, `run-log.jsonl`, `treatment/v5` and the JSON Schemas of 0.x are gone.
- **Runs, suites and treatments of 0.x are not readable by 1.0.** An experiment made by 0.x is recognized, named and refused (exit 5); open it with 0.7.x ([ADR-0021](docs/adr/0021-release-1-0-0-and-deprecation.md)). A 0.x suite is not read either; a migration helper is planned after the release. The frozen compatibility corpus of 0.x runs is removed with the engine that read it.
- **Isolation by container.** Each stage runs in its own container with only the folders the flow lists for it mounted, read-only root, no extra capabilities, and no network unless its stage asks. The plan (who may read and write what) is printed and confirmed before every run (`--yes` skips the question).
- **Loops replace the inner iteration loop, and loops can hold loops.** A task repeats `agent`, `smoke`, `gate` until all of them pass or `max_tries` is reached. A stage that does not pass sends its loop back to its start (a smoke fail skips the gate for that try); there is no `decides`. Every loop has its own `max_tries` (10 when left out). A loop inside a loop has its own, and when it runs out it fails the loop around it. A try of a stage is its own count of starts (`AGENTTRIAL_TRY`, `try-<n>`), the state keeps `tries` per loop (`--max-tries`, alias `--max-iters`). In the shipped blueprints the smoke check sits in its own inner loop (4 tries: the first turn and 3 retries, as in 0.x), so a smoke fix does not use one of the 10 tries of the task loop. One difference from 0.x: when the inner loop runs out, the gate does not run in that try (in 0.x it still did). A stall exits 6 and resumes with the same command; a stalled task's earlier results are kept under `results/stalled/`.
- **A new skill, `blueprint-design`, and a no-interview demo.** `blueprint-design` picks the blueprint for the user (an example from the catalog), says what it picked and why with the flow in a picture, and asks one question: accept, know more, or create your own; it copies, changes or creates a blueprint only when asked. `suite-design` runs the free starter demo with no questions when the user only wants to see how it works, and `run-experiment` skips the go-ahead when nothing will be spent.
- **A "round" is now a "try".** The loop limit is `max_tries` (flag `--max-tries`, alias `--max-iters`), the stage variable is `AGENTTRIAL_TRY`, the state and record key is `try`, result folders are `try-<n>`, and the report column is `tries`. A task gets up to `max_tries` tries, the first included; each try after the first is a retry. A stage re-run after a crash is an attempt.
- **The runner is blind to stages ([ADR-0023](docs/adr/0023-the-runner-is-blind-to-stages.md)).** It knows no stage by name and has no flag that changes a stage: `--model`, `--base-url`, `--api-key-env`, `--price-*`, `--context`, `--agent`, `--stub-script`, `--temperature`, `--reasoning-effort` and `--description` do not exist. An arm is a treatment folder (`--treatment <folder>` or the suite's `treatments/<arm>/`); a key is a host variable a stage lists in its `run.pass_env`; the report is built from `record.jsonl` and the status of each loop's stages; a regressions column now comes only from a stage that reports `regressions` in its `usage` (a stage's own details are in its `result.json`). A test fails if the runner source names a stage purpose. A stage file has two parts: what the runner governs the flow with (`environment`, `timeout_seconds`, `retry`, `unenforced`) and an opaque `run` block that only the stage's environment reads. The runner has no token cap and reads nothing inside a result's `details` or `usage`; the Python agent stage keeps its own `MAX_TASK_TOKENS`, and the report sums whatever numbers stages report under `usage`, by key name. A short, reviewed list of the names the runner reads (`src/agenttrial/flow/contract.py`) is enforced by tests. The stub arm takes no key (`pass_env: []`). Neither the runner nor an environment holds or reports a secret value: a container gets `-e NAME` and the engine fetches the value; one mandatory last step hides secrets in the whole run folder by their shape and by the long values of the runner's own shell, best effort, and reports a finding.
- The runtime dependencies are now `pyyaml` only. `httpx` and `radon` live in the stage images, pinned in the blueprint. The CI no longer installs Go, Java or Node.

### Added

- `src/agenttrial/flow/` (the runner core, standard library only) and `src/agenttrial/flowio/` (strict YAML loader, container environment, experiments on disk, fork, report, CLI). Experiments are created atomically, repeating a command resumes, a finished `--tasks` range is refused, and exit codes `0` to `7` keep their 0.x meaning.
- `python-dev-one-gate` (now in the blueprints repository): the 0.7.0 behavior as a ready-made flow, with its own stage programs (`programs/`, including the moved agent, gate, smoke check and metrics code) and `docker/` with the two stage images and `docker/build.sh`. Proven with real containers and a real model ([docs/proof-runs.md](docs/proof-runs.md)).
- `blueprints/longitudinal-typescript`, `longitudinal-go` and `longitudinal-java` (Gradle) with `examples/minimal-<language>`: the languages that ran on 0.x through the `command` adapters, now as blueprints. They share one stdlib-only checks program (`check.py`: build in a copy of the code, then drive the program with the hidden scenarios over JSON lines) and reuse the Python blueprint's agent image. A container environment may set `tmp_exec` (so a checks stage can run a binary it just built) and `how_to_get` (a hint shown when its image is missing).
- `schemas/` (YAML schemas for every kind, frozen by a hash snapshot) and `examples/minimal` (a two-task suite that ships a `stub` arm and runs for free).
- New governance: invariants INV-01 to INV-13 rewritten for the new layout, with tests for the runner's blindness, access lists, scrubbing, check codes and layers; skills `suite-design` and `run-experiment` start from the blueprint when a user has no flow.

### Added (blueprints and build)

- **A suite names a blueprint; blueprints live outside the tool ([ADR-0024](docs/adr/0024-suites-name-a-blueprint-and-build-comes-before-run.md)).** A suite holds tasks, hidden checks, a brief and arms. How it runs (flow, stages, environments, programs, images) is in a blueprint folder with a `blueprint.yaml`, found by `--blueprint <root folder>`. New kind `Blueprint` (schema `blueprint`), new check codes `BLUEPRINT_MISSING`, `BLUEPRINT_MISMATCH`, `NEEDS_MISSING`, new loader code `SUITE_HAS_FLOW`.
- **`agenttrial build` runs once per experiment, before `run`.** It checks the suite against its blueprint, freezes a snapshot of both (`snapshot/blueprint/`), builds the images of every stage and checks the machine, printing each step and the next command. `run` runs one arm of a built experiment: the first run of an arm checks its treatment folder and freezes it when the plan is confirmed (a failed check, fork or preflight leaves no arm) (`--treatment`, or the suite's `treatments/<arm>/`), and no new `build` is needed. `run` no longer takes `--suite`.
- The ready-made blueprints (`python-dev-one-gate`, `go-dev-one-gate`, `java-dev-one-gate`, `typescript-dev-one-gate`) and their example suites moved to the `agenttrial-blueprints` repository. The tool ships one dummy, `blueprints/starter`, with `examples/starter`, which runs with no Docker, no model and no key.
- A mandatory last step hides secret-looking values in the whole run folder without knowing any variable name (best effort); a stage lists the variable names it takes under `run.pass_env`.

### Removed

- `blueprints/longitudinal-*`, `docker/` and `examples/minimal*` of this draft (see above), image-id pinning in provenance, the `--suite` flag of `run`, and the `add_stages` field of a treatment: an arm never adds a stage (every stage is in the blueprint's flow; an arm turns stages off and changes settings, access and files). The check codes `ARM_INSERT_POINT`, `ARM_STAGE_EXISTS` and `ARM_STAGE_MISSING` are gone with it.
- The 0.x engine (`core/`, `contracts/`, `adapters/`, `report/`, the old CLI), its tests, and the examples `minimal-v1`, `minimal-go`, `minimal-java` and `minimal-typescript` of 0.x (they return rebuilt on blueprints, see Added).

## [0.7.0] - 2026-12-28

### Added

- Language-neutral `command` smoke check and gate ([ADR-0012](docs/adr/0012-language-neutral-command-adapters.md), [docs/adapters/command.md](docs/adapters/command.md)): a suite for any language with a command-line toolchain (Go, Java, ...) runs a build command after each agent turn and a black-box gate that drives the built program with the existing scenario files over JSON lines on stdin and stdout (fresh process per scenario, cumulative scenarios, same strict comparison and failure kinds as `python_subprocess`). Build outputs go to a temporary directory outside the workspace, and only toolchain environment variables reach the build, never provider keys. No core change.
- `examples/minimal-go`, `examples/minimal-java` and `examples/minimal-typescript` (Node.js 24, no build step): the same two tasks and scenario files as `minimal-v1`, for an agent that writes a Go, a Java or a TypeScript program. Offline-runnable with the `stub` agent; they need `go`, `javac` and `java`, or `node` 24 on the machine (CI installs all of them).

### Changed

- **BREAKING (Python API):** agent and vendor settings moved out of the core treatment ([ADR-0011](docs/adr/0011-adapter-owned-agent-config-and-treatment-v5.md)). New `treatment/v5` keeps only identity in core and stores everything an agent adapter owns (`provider`, `base_url*`, `api_key_env`, `temperature`, `reasoning_effort`, prompt and tool hashes, `stub_script_sha256`, `pricing`) in an opaque `agent_config` with `agent_config_version` and `agent_config_sha256`. `TreatmentSpec` and `TreatmentInput` lose those fields and gain `agent_config`; `AdapterRegistry.register_agent` takes an optional config schema and version, and `agent_config` is validated before the agent is built. Every older treatment (`v1` to `v4`) still reads: it is upcast in memory. The CLI flags, run logs and reports are unchanged. We know of no out-of-tree code that uses these Python types, so in practice the break affects only code inside this repository, which is updated. Older releases refuse `treatment/v5` with an upgrade message. The `direct_api` adapter now logs the "pricing unknown" warning itself.

## [0.6.1] - 2026-12-28

### Added

- Canary out-of-tree adapter (`tests/canary/`): an `Agent`, `SmokeCheck`, `Gate` and `Metrics` for a made-up non-Python language, written with only the public contracts and the `AdapterRegistry`, running a full experiment through the real engine (cumulative gate, gate feedback, smoke fix turn, adapter-owned config validation, report). If adding a language ever needs a change in `core/`, these tests fail. `tests/architecture/test_acceptance_isolation.py` now covers the canary too. Finding: the engine always requests a collector named `baseline_git` (documented as always-on), so an outside adapter set must register one under that name.
- Compatibility corpus (`tests/compat/`): real runs written by every release from `v0.1.0` to `v0.6.0`, frozen with a hash manifest. One set comes from the offline `stub` agent and includes a forked arm written by each release; the other comes from each release's own `direct_api` against a loopback fake provider, so it keeps model, tokens, cost, a recorded retry, and the adapter extras of that era. Today's `status`, `report`, in-place fork, and cross-experiment fork must read all of them without rewriting the published log. Schema upcasters are now covered by real data from each era, not only synthetic samples.
- Blind delivery on gate-feedback turns: `tests/acceptance/test_feedback_blind_delivery.py` checks that the feedback the agent receives carries only the failures the gate reported (first 15, with the "showing N of M" line), nothing about other scenarios, hooks, or later tasks, and that the workspace shows no scenario, hook, or task files on a feedback turn. INV-07 no longer relies on the gatekeeper alone for these turns.
- Layer 1 engine acceptance suite, fourth part (isolation, privacy, reports): `tests/acceptance/test_arm_and_run_isolation.py` checks that two arms get only their own context and workspace, a stalled arm does not change another arm's result or totals, a second run of an arm starts from scratch, `--tasks` runs exactly the selected tasks, and a bad `--tasks` value fails before anything runs and leaves no experiment. `tests/acceptance/test_privacy_and_report_determinism.py` injects paths, an API key, and bearer-style tokens through every channel (smoke, gate and its feedback to the agent, metrics, agent errors, arm description, a crashing gate) and scans every persisted artifact, and checks the report is byte-identical on regeneration. The kit's `failure()` builder gained an `actual` argument.
- Layer 1 engine acceptance suite, third part (recovery and integrity): `tests/acceptance/test_resume_and_recovery.py` simulates a kill mid-task and checks that the completed iteration stays in the log, resume resets the workspace to the task's base commit, starts a new attempt with the task prompt, records `task_resumed`, does not re-run passed tasks, and that `report` counts the crashed attempt's completed iterations. `tests/acceptance/test_snapshot_integrity_and_forks.py` checks that a modified or incomplete snapshot is refused before the agent runs (on resume and before a fork), and that a failed cross-experiment fork (unknown source, different suite, locked source, task not passed) creates nothing and leaves the source untouched.
- Layer 1 engine acceptance suite, second part: `tests/acceptance/test_turn_result_state_matrix.py` pins every row of the turn-result state table in `docs/architecture.md` section 3 (infra error skips smoke and gate; step, token and context caps get no smoke retries and still reach the gate; `auto_smoke_retries = 0` skips smoke only; smoke fix turns stay inside one iteration and their tokens count; exhausted retries still reach the gate; infra error or a cap inside a smoke fix turn; `max_iters` and token-budget stops; gate feedback, regression, then pass with exact `failure_class` and `regression_task_ids`). The fake kit shares one schema registry, which makes engine runs about four times faster.
- Layer 1 engine acceptance suite (RFC-0001 section 3), first part: `tests/acceptance/` checks blind delivery (the agent never sees scenarios, hooks, or other tasks' files or prompts; the standing brief is the suite's neutral brief) and frozen `--context` blocks (given order on every task, unchanged after a resume even if the source files change). It runs the real engine against a shared, contract-verified fake kit in `tests/fakekit/` (in-memory workspace, scripted agent, smoke, gate, metrics, engine harness). The contract tests now run these fakes next to the real adapters, replacing four private copies, and `tests/architecture/test_acceptance_isolation.py` keeps the suite free of adapter imports and private names.
- Layer 3 wiring tests in `tests/wiring/` (RFC-0001 section 4), part of `scripts/check.sh`: the real `agenttrial` executable from another working directory (documented exit codes `0`, `2`, `3`, `4`, `5`, `--json` stdout purity, a second process refused by a held run lock) and the full `CLI -> AdapterRegistry -> ExperimentEngine -> DirectApiAgent` path over loopback HTTP against a scripted fake endpoint (both tasks solved, blind delivery on the wire, per-path telemetry, token and cost totals, `--log-http` wire log, no key or local path in outputs, stall exit `6`, provider 5xx exit `7`).
- Architecture fitness checks in `tests/architecture/` (RFC-0003 section 4): every invariant in `AGENTS.md` and every ADR from 0010 on must name a check that exists; adapter and vendor terms and module size, longest function and complexity in `core/` and `contracts/` may not grow past `tests/architecture/baseline.json`; and doc facts (ADR index and ranges, adapter and skill lists, schema kind count) must match the code and folders. `.github/CODEOWNERS` now also protects `src/agenttrial/core/` and `tests/architecture/`.

### Fixed

- `direct_api` file telemetry: drive-relative paths such as `C:x.py` are now masked as outside the workspace, outside-workspace paths never enter `missing_paths`, and an `OSError` from `exists()` (for example an over-long filename) no longer escapes.
- Merging adapter extension count maps across turns now enforces the 1000-key cap (overflow is folded into `<other>`) and only sums maps whose keys are all strings.

## [0.6.0] - 2026-12-27

### Changed

- Hygiene test now also rejects email addresses (except `example.*` / `noreply`), credentials in URLs, `file:///` links, Windows user paths, and more token formats in every repo text file, plus terms from an optional local, gitignored `.private-denylist` (or `AGENTTRIAL_PRIVATE_DENYLIST`).

### Added

- Contributor governance: invariant-style `AGENTS.md` (INV-01..INV-13, each naming its check), folder-level `AGENTS.md` files with `CLAUDE.md` symlinks in `core/`, `contracts/`, `adapters/`, and `tests/`, a `gatekeep` skill and `gatekeeper` reviewer agent, and a Claude Code `PreToolUse` hook (`scripts/hooks/require_gatekeep.py`) that blocks `gh pr create` until the gatekeeper passed on the current commit. Folder-level agent files are excluded from the wheel.
- `import-linter` independence contract: adapters may not import each other (previously documented but not enforced).
- ADR-0010 (invariant-based contributor governance and pre-PR gatekeeper); ADRs now state `Enforced by:`.
- `direct_api` records per-path tool telemetry in `extensions["direct_api"]` on every iteration: `files_read`, `files_edited`, `missing_paths` (tool calls on files or directories that did not exist), and `failed_tool_calls_by_name`. Paths are workspace-relative, outside paths are masked, and each map is capped at 1000 paths. No schema or contract change (`extensions` is already an open object).
- `_merge_telemetry` now sums any integer count or `{key: count}` map inside an adapter's extensions, not only `tool_calls_by_name` and `truncated_responses`.

### Fixed

- `CODEOWNERS` existed both at the root and in `.github/`. GitHub uses only `.github/CODEOWNERS`, so the root file's protected paths were never applied; they are now merged into `.github/CODEOWNERS` and the root file is removed.
- `docs/reference/contracts.md` header still described the pre-freeze state, and it claimed core and adapters never exchange raw config although `SmokeCheck`, `Gate`, and `Metrics` take `config: Any`.
- `.github/PULL_REQUEST_TEMPLATE.md` asked for a "Phase 1 step".
- `docs/architecture.md` section 6 layout tree (schema versions, ADR range, all `core/` modules, test folders, contributor tooling, `docs/design/`) and `llms.txt` ADR range were out of date.

## [0.5.0] - 2026-12-27

### Added
- Cross-experiment `--fork-from [<source_exp>/]<arm>[:<run_id>][@<task_id>]` support on `agenttrial run` (backward-compatible with same-experiment syntax). Creating a new experiment via a cross-experiment fork clones the verified source `snapshot/` automatically without needing `--suite`, verifies matching `suite_sha256` and free source lock, requires the source `.workspaces/<arm>/<run_id>/.git` checkout (hinting to restore its git bundle when absent), and rolls back cleanly on setup errors.
- `schemas/treatment/v4.schema.json` (leaving frozen `v1`, `v2`, and `v3` untouched) adding nullable `forked_from.experiment_id`, with an in-memory `v3 -> v4` upcaster defaulting `experiment_id` to `null` ([ADR-0009](docs/adr/0009-treatment-v4-cross-experiment-fork.md)).
- Additive optional `ForkOrigin.experiment_id: str | None = None` field and contract/schema/integration/CLI tests.
- `report --json` exposes `forked_from.experiment_id`; `REPORT.md` and plain-text reports render `Forked from <source_exp>/<arm> at <task>` for cross-experiment forks while keeping same-experiment output unchanged. Target experiments remain fully readable standalone even if the source experiment directory is moved or deleted.

## [0.4.0] - 2026-12-27

### Added
- Provider-neutral `--reasoning-effort <level>` CLI flag on `agenttrial run` as a frozen treatment variable (empty/whitespace values exit `2`; rejected on resume with `E_TREATMENT_FROZEN`).
- `schemas/treatment/v3.schema.json` (leaving frozen `v1` and `v2` untouched) with an in-memory `v2 -> v3` upcaster defaulting `reasoning_effort` to `null` ([ADR-0008](docs/adr/0008-treatment-v3-reasoning-effort.md)).
- Additive optional `TreatmentSpec.reasoning_effort: str | None = None` field and contract/schema/CLI tests.
- `direct_api` now includes `"reasoning_effort"` in Chat Completions payloads only when configured (omitted when unset, preserving provider defaults).
- `report --json` includes `reasoning_effort` per arm, and `REPORT.md` appends `reasoning_effort=<level>` to arm notes only when non-`null` (keeping existing `null` reports byte-identical).

## [0.3.1] - 2026-12-27

### Fixed
- Wired `--log-http` end-to-end (`cli.py` -> `RunConfig` -> `configure_logging` -> `DirectApiAgent`) to write redacted, `PathScrubber`-scrubbed JSONL wire logs (one JSON object per HTTP call, no `Authorization` headers or API keys) to `.logs/<arm>/<run_id>.http.jsonl` while keeping `.logs/<arm>/<run_id>.log` and `stderr` clean (#31).
- Fixed 30s heartbeat log context propagation and moved heartbeat lines to `DEBUG` level (#30).

### Changed
- Cleaned up README Learn More documentation links (#29).

## [0.3.0] - 2026-12-25

### Added
- `schemas/run-log/v2.schema.json` and built-in in-memory `v1 -> v2` upcaster: `task_started.limits` now records `request_timeout` and `provider_retries` (nullable for historical `v1` events), eliminating false `limits_changed` diffs on resume while keeping mixed `v1` + `v2` `run-log.jsonl` streams fully compatible ([ADR-0007](docs/adr/0007-run-log-v2-treatment-v2-and-forward-schema-guard.md)).
- `schemas/treatment/v2.schema.json`, built-in `v1 -> v2` upcaster, additive `TreatmentSpec.description`, and frozen `--arm-description` CLI flag on `agenttrial run` (path-scrubbed and surfaced in `REPORT.md`, `report --json`, and `status --json`).
- Forward-schema startup guard (`UnsupportedSchemaVersionError`): `run`, `status`, and `report` fail fast (exit `3`, `E_VALIDATION_FAILED`) with an explicit upgrade hint whenever any experiment file (including sibling `treatments/*/treatment.json`) declares a newer `schema_version` than supported, without mutating `run-log.jsonl`.
- Dedicated backward/forward schema compatibility test suite (`tests/schemas/test_schema_forward_backward.py`) and end-to-end mixed `v1`/`v2`/simulated-`v3` CLI integration tests.

### Changed
- `REPORT.md` `## Regression Episodes (MTTR)` now always includes attempt numbers (`<task_id> a<attempt> i<iteration>`, for example `task_18 a1 i1` -> `task_18 a2 i1`), and `report --json` exposes `start_attempt` and `end_attempt`.
- Added `?cacheSeconds=3600` to the README PyPI version badge for faster release refresh.

## [0.2.0] - 2026-12-25

### Changed
- Raised operational safety defaults so multi-file runs do not stall prematurely (tighten on demand via CLI flags):
  - `--max-iters`: `5` -> `10`
  - `--max-task-tokens`: `8,000,000` -> `20,000,000`
  - `--max-response-tokens`: `8,192` -> `16,384`
  - `--step-cap`: `60` -> `150`
  - `--request-timeout`: `120.0s` -> `240.0s`
  - `--provider-retries`: `3` -> `5`
- Documented the generous-defaults / tighten-on-demand policy in `docs/reference/cli.md`.

### Added
- `pip-audit` dependency vulnerability audit in PR CI (`.github/workflows/ci.yml`).
- Auto-creation of GitHub Releases on `v*` tags after PyPI publish.
- `CONTRIBUTING.md` and `.github/CODEOWNERS`.
- README badges, PyPI install instructions (`pip`, `pipx`, `uv`), example `REPORT.md` table, and layer-boundary Mermaid diagram in `docs/architecture.md`.

## [0.1.0] - 2026-12-25

### Added
- Longitudinal A/B experiment engine with snapshot-first isolation, append-only `run-log.jsonl`, deterministic `REPORT.md`, resume, and `--fork-from` arm branching.
- Phase 1 adapters: `local_git` workspace, `direct_api` and scripted `stub` agents, `python_callable` smoke check, `python_subprocess` black-box gate, and `baseline_git` / `python_ast` metrics collectors.
- Five versioned JSON Schemas (`suite`, `scenario`, `provenance`, `treatment`, `run-log`) with in-memory upcaster and strict path-privacy scrubbing.
- Full CLI (`validate`, `inspect`, `adapters`, `schemas`, `guide`, `run`, `status`, `report`) with `--json` output and exit codes `0`-`7`.
- Bundled vendor-agnostic skills (`suite-design` and `run-experiment`) for AI assistants.
- Recorded `extensions.direct_api.truncated_responses` for `finish_reason=length` turns.
- Resumable operational flags: `--max-response-tokens`, `--request-timeout`, and `--provider-retries`, with unified `limits_changed` logging across tasks.
- Initial PyPI Trusted Publishing release (`agenttrial==0.1.0`).
