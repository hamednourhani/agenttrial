# Phase 1 Implementation Plan

> **Status:** Normative
> **Read this when:** Picking the next Phase 1 implementation PR or verifying step completion.
> **Source of truth:** Adapter list in [../reference/contracts.md §1](../reference/contracts.md#1-phase-1-adapter-table-canonical-home); schemas in [../reference/schemas.md](../reference/schemas.md).

Execute steps in order. Do not start the next step until the current step's completion criterion passes.

---

## Allowed Phase 1 Dependencies
- `src/agenttrial/contracts/`: **stdlib only**.
- Core & adapters: `jsonschema` (schema validation), `httpx` (OpenAI-compatible HTTP client; no LangChain/LangGraph), `radon` (`python_ast` CC/MI).
- Dev tooling: `pytest`, `ruff`, `pyright`.

---

## Step 1: Contracts, Schemas & Toy Fixture (PR #2)
- Create `pyproject.toml` (Python `>= 3.11`, `uv`, `ruff`, `pyright`, `[project.scripts]` -> `agenttrial`) and `pricing.json` keyed by `(host, model)`.
- Freeze `src/agenttrial/contracts/` dataclasses and 5 `Protocol` definitions (stdlib-only; `session_mode` default `cold_per_task`, `attempt` on `AgentRequest`, `context_overflow`, `step_index: int | None`, `AdapterRegistry` factory signatures).
- Commit all 5 JSON Schemas under `schemas/{suite,scenario,provenance,treatment,run-log}/v1.schema.json`.
- Create `examples/minimal-v1/` (2 tiny tasks, `scenario/v1` files, `stub_script.json`).
- **Done when:** `uv sync`, `uv run ruff check`, `uv run pyright`, and `tests/schemas/` validation against `examples/minimal-v1/` pass.

## Step 2: SchemaRegistry, Upcaster & Mechanical Doc Checks
- Implement `SchemaRegistry` + ~20-line in-memory upcaster chain (`v1 -> latest -> canonical dataclass`).
- Implement `validate` checks (natural sort, 1:1 pairing, unique scenario IDs, `supersedes` earlier-task rule, strict path containment, `hooks.py` syntax without executing).
- Add automated CI tests for: simulated `v2` upcast, tagged `` ```json schema=<kind>/v1 `` blocks in `docs/` validating against schemas, relative Markdown links **and `#anchor` slugs**, zero long dashes, zero domain identifiers in `src/`.
- **Done when:** `uv run pytest tests/schemas/` passes including all doc/hygiene checks.

## Step 3a: Core Plumbing & Hygiene
- Implement `AdapterRegistry`, `SuiteResolver`, `Snapshotter` (atomic temp-dir rename, `provenance.json` written last, directory SHA-256 re-verification), `EventLogger` (`flock` single-line append), `PathScrubber` (resolved + unresolved roots + generic fallback regex), `FeedbackFormatter` (max 15 failures, field cap, path-scrubbed), `.gitignore` auto-creation, and `.locks/<arm>/<run_id>.lock`.
- **Done when:** unit tests cover atomic snapshot creation, corruption mismatch, `PathScrubber` fallback regex, lock collision prevention, and `FeedbackFormatter` capping.

## Step 3b: Engine Loop, Resume, Fork & Scripted `stub` Agent
- Implement the turn-result state table (`infra_error` stops immediately; `step_cap`/`token_cap`/`context_overflow` run gate on partial work; `auto_smoke_retries=0` skips smoke), `failure_class` derivation, resume (loads frozen `treatment.json`, never re-reads live `--context`), `--fork-from` (history-preserving clone + `inherited_task_ids` + `arm_forked`), and scripted `stub` agent (`--stub-script` with fault-injection knobs).
- Engine returns a typed outcome enum (CLI maps to exit codes in Step 7).
- **Done when:** `tests/integration/test_engine_stub_integration.py` passes all scenarios using scripted `stub` + stub adapters and zero network calls.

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

## Step 7: CLI, `REPORT.md` & Offline Quickstart
- Implement all 7 CLI commands (`validate`, `inspect`, `adapters`, `schemas`, `run`, `status`, `report`) with ID regex, `--runs-root` precedence, mode inference, engine-outcome-to-exit-code mapping (`0-7`), golden-tested `--json` shapes, exact MTTR calculation, `iteration_finished`-summed totals, and byte-identical `REPORT.md`.
- **Done when:** Every command in the [README offline quickstart](../../README.md#offline-quickstart-no-api-key-required) runs cleanly, `agenttrial validate examples/minimal-v1` exits `0`, and all end-of-iteration checks in [AGENTS.md](../../AGENTS.md#end-of-iteration-checks-definition-of-done) pass.

## Step 8: Real-Suite Conformance
- Migrate a real multi-task suite (with its reference implementation and mutation tests) into `agenttrial-suites`, and run `agenttrial`'s `python_subprocess` gate against that reference implementation.
- **Done when:** 100% of active scenarios pass against the reference implementation and the suite's mutation test kills match baseline before running any real LLM experiment.
