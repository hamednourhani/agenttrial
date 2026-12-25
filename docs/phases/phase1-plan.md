# Phase 1 Implementation Plan

> **Status:** Normative
> **Read this when:** Picking the next Phase 1 implementation PR or verifying step completion.
> **Source of truth:** Adapter list in [../reference/contracts.md §1](../reference/contracts.md#1-phase-1-adapter-table-canonical-home); schemas in [../reference/schemas.md](../reference/schemas.md).

Execute steps in order. Cover every step's important behavior with tests in the same PR before moving on. Do not start the next step until the current step's completion criterion passes.

---

## Allowed Phase 1 Dependencies
- `src/agenttrial/contracts/`: **stdlib only**.
- Core & adapters: `jsonschema` (schema validation), `httpx` (OpenAI-compatible HTTP client; no LangChain/LangGraph), `radon` (`python_ast` CC/MI).
- Dev tooling: `pytest`, `ruff`, `pyright`.

---

## Step 1: Contracts, Schemas, Toy Fixture & Enforcement Gate (PR #2)
- Create `pyproject.toml` (Python `>= 3.11`, `uv`, `ruff` incl. `T20`, `BLE001`, `S110`, `S112`, `TRY`, `PGH`, `pyright`, `import-linter` contracts, `[project.scripts]` -> `agenttrial`) and `pricing.json` keyed by `(host, model)`.
- Add `scripts/check.sh` (single DoD gate), `.github/workflows/ci.yml` (runs `scripts/check.sh` on pull requests and `main`), `CODEOWNERS`, PR template, `tests/allowed_deps.txt`, stdlib-only `contracts/` AST check, and vendor/domain denylist test.
- Freeze draft `src/agenttrial/contracts/` dataclasses (`ErrorInfo`, `provider_retries`, `backoff_ms`, `SessionMode = Literal["cold_per_task"]`, `step_index: int | None`) and 5 `Protocol` definitions + factory signatures.
- Commit all 5 JSON Schemas under `schemas/{suite,scenario,provenance,treatment,run-log}/v1.schema.json`.
- Create `examples/minimal-v1/` (2 tiny tasks, `scenario/v1` files, `stub_script.json`, and a short `AGENTS.md` template).
- **Done when:** `scripts/check.sh` passes on Step 1 scope (`ruff`, `pyright`, `import-linter`, `tests/schemas/` against `examples/minimal-v1/`).

## Step 2: SchemaRegistry, Upcaster, Drift Guards & Doc Checks
- Implement `SchemaRegistry` + ~20-line in-memory upcaster chain (`v1 -> latest -> canonical dataclass`).
- Implement `validate` checks (natural sort, 1:1 pairing, unique scenario IDs, `supersedes` earlier-task rule, strict path containment, `hooks.py` syntax without executing).
- Add drift guards & doc checks to `scripts/check.sh`: `tests/contracts/contract_surface.json` and `tests/schemas/schema_hashes.json` (draft until Step 8), registry-completeness test, simulated `v2` upcast, tagged `` ```json schema=<kind>/v1 `` validation, doc `agenttrial` bash command argparse check, relative links + `#anchor` slugs, zero long dashes, placeholder-aware local-path check.
- **Done when:** `scripts/check.sh` passes including all schema, drift-guard, and doc checks.

## Step 3a: Core Plumbing, Observability & Hygiene
- Implement `AdapterRegistry`, `SuiteResolver`, `Snapshotter` (atomic temp-dir rename, `provenance.json` written last, directory SHA-256 re-verification), `EventLogger` (`flock` single-line append), `PathScrubber` (resolved + unresolved roots + generic fallback regex + stdlib logging filter), `FeedbackFormatter` (max 15 failures, field cap, `feedback_truncated` + visible `"showing N of M"` line), stdlib logging setup (`.logs/<arm>/<run_id>.log` auto-gitignored), `.locks/<arm>/<run_id>.lock` + `.state.json`.
- **Done when:** unit tests cover atomic snapshot creation, corruption mismatch, `PathScrubber` logging filter + fallback regex, lock collision prevention, and `FeedbackFormatter` truncation.

## Step 3b: Engine Loop, Resume, Fork, Fault Injection & Scripted `stub` Agent
- Implement the turn-result state table (`infra_error` stops immediately; `step_cap`/`token_cap`/`context_overflow` run gate on partial work; `auto_smoke_retries=0` skips smoke), `failure_class` derivation, resume (loads frozen `treatment.json`, rejects treatment flags outright, never re-reads live `--context`), `--fork-from` (history-preserving clone + `inherited_task_ids` + `arm_forked`), and scripted `stub` agent (`--stub-script` with fault-injection knobs).
- Engine returns a typed outcome enum (CLI maps to exit codes in Step 7).
- **Done when:** `tests/integration/test_engine_stub_integration.py` passes all 13 rows of the [no silent degradation table](../reference/observability.md#5-no-silent-degradation-table), plus delete-source-suite-then-resume and delete-context-then-resume tests.

## Step 4: `local_git`, `python_callable` & `python_subprocess` Adapters
- Implement `local_git` (pinned identity, `reset_to_commit`, `diff_stats`, history-preserving `init_from_commit`, `export_clean`).
- Implement `python_callable` (`expect_method: "handle"`, fresh subprocess, allow-listed env, timeout) and `python_subprocess` (`handle()` protocol, fresh instance per scenario, dedicated result-file verdict channel, scalar vs container strictness, 0-based `{i}`, opt-in `run_hook` + `hook_args` inside child process).
- **Done when:** `tests/contracts/test_{workspace,smoke,gate}_contract.py` pass for both real and stub adapters, including stray `print()` safety, forced-traceback `PathScrubber` test, and env-scrub API-key isolation test.

## Step 5: `direct_api` Agent Adapter
- Implement `direct_api` (OpenAI-compatible HTTP via `httpx`, `--api-key-env` required with `--base-url`, no `.env` auto-load, 3 backoff retries, `120s` timeout, HTTP 400 -> `context_overflow`, 6 path-jailed tools with exact caps, committed prompt/tool schema assets + pinned SHA-256 test, `cold_per_task` session reset, `(host, model)` pricing snapshot, `temperature: null` omission).
- **Done when:** `tests/contracts/test_agent_contract.py` passes with mocked HTTP responses.

## Step 6: `baseline_git` & `python_ast` Metrics Collectors
- Implement both `baseline_git` and `python_ast` (`radon` CC/MI + 6-line normalized duplication formula). Both are required before Phase 1 exit.
- **Done when:** `tests/contracts/test_metrics_contract.py` passes for both collectors (including `available=False` on parse error).

## Step 7: CLI, Console UX, Playbooks, `REPORT.md` & Offline Quickstart
- Implement CLI commands (`validate`, `inspect`, `adapters`, `schemas` / `schemas show <kind>`, `guide {using,suites,analysis}`, `run`, `status`, `report`) with ID regex, `--runs-root` precedence, stdout-only results / stderr logs, `-v/-q/--log-level/--log-http`, 30s heartbeat, live/stale `status` states, `--json` failure shape + stable error codes, engine-outcome-to-exit-code mapping (`0-7`), exact MTTR calculation, `iteration_finished`-summed totals, and byte-identical `REPORT.md`.
- Package `docs/agents/*.md` and `schemas/` as resources so installed users have them without cloning the repo.
- Confirm `.github/workflows/ci.yml` (added in Step 1) covers all new CLI/packaging checks and is set as a required status check on `main`.
- **Done when:** Every command in the [README offline quickstart](../../README.md#offline-quickstart-no-api-key-required) runs cleanly, `agenttrial validate examples/minimal-v1` exits `0`, and `scripts/check.sh` passes cleanly (locally and on CI).

## Step 8: Real-Suite Conformance & v1 Freeze
- Migrate a real multi-task suite (with its reference implementation and mutation tests) into `agenttrial-suites`, and run `agenttrial`'s `python_subprocess` gate against that reference implementation.
- **Done when:** 100% of active scenarios pass, mutation test kills match baseline, and `contract_surface.json` / `schema_hashes.json` transition from draft to frozen.

## Step 9: Verify and Finalize the Vendor-Agnostic Skills (`suite-design`, `run-experiment`)
- Two interactive skills live in `.claude/skills/` (plain Markdown playbooks, references, templates; no new CLI command, no new dependency), designed for minimal user effort: they ask only the goal, the provider and model when not discoverable, the suite and results locations, and one go-ahead before spending money; they decide and disclose everything else. **`suite-design`** (7 steps: silent preflight, goal and fit, understand and crunch the domain into tasks and checks, runs and settings, locations, write and validate and prove, hand off with feedback) and **`run-experiment`** (5 steps: readiness, go-ahead, run and monitor, handle problems, report and feedback).
- Requires Step 7 (CLI and `--json`) and Step 8 (a real suite has exercised the gate).
- Follow the "Maintaining this skill" checklist at the end of each `SKILL.md`; the interaction protocol, stage lists, content requirements, install matrix, tests, and acceptance walkthrough are in [step-9-suite-design-skill.md](step-9-suite-design-skill.md).
- **Done when:** both checklists are complete, `templates/suite/` is identical to `examples/minimal-v1/` and valid, `tests/skills/` passes (frontmatter and stage structure, interaction contract and required decisions present, every CLI command and `run` flag covered by the skills, no vendor tool names, commands parse, error table complete both ways, stub reference and mutant workflow), the two-domain acceptance walkthrough is recorded in the PR for both skills, the verification lines are updated, and all end-of-iteration checks in [AGENTS.md](../../AGENTS.md#enforcement--definition-of-done) pass.
