# Phase 1 Implementation Plan

> **Status:** Normative
> **Read this when:** Picking the next Phase 1 implementation PR or verifying step completion.
> **Source of truth:** Boundaries in [../reference/contracts.md](../reference/contracts.md) and [../reference/schemas.md](../reference/schemas.md).

Execute steps in order. Do not start the next step until the current step's completion criterion passes.

---

## Step 1: Contracts, Schemas & Toy Fixture (PR #2)
- Create `pyproject.toml` (Python `>= 3.11`, `uv`, `ruff`, `pyright`, `[project.scripts]` -> `agenttrial`) and `pricing.json`.
- Freeze `src/agenttrial/contracts/` dataclasses and 5 `Protocol` definitions (stdlib-only, well-documented docstrings).
- Commit all 5 JSON Schemas under `schemas/{suite,scenario,provenance,treatment,run-log}/v1.schema.json`.
- Create `examples/minimal-v1/` (2 tiny tasks, black-box scenarios, zero API keys needed).
- **Done when:** `uv sync`, `uv run ruff check`, `uv run pyright`, and `tests/schemas/` validation against `examples/minimal-v1/` pass.

## Step 2: SchemaRegistry, Upcaster & Mechanical Doc Checks
- Implement `SchemaRegistry` + ~20-line in-memory upcaster chain (`v1 -> latest -> canonical dataclass`).
- Implement `validate` checks (natural sort, 1:1 pairing, unique scenario IDs, `supersedes` earlier-task rule, strict path containment, `hooks.py` syntax without executing).
- Add automated CI tests for: simulated `v2` upcast, JSON blocks in `docs/` validating against schemas, relative Markdown links resolving, zero long dashes, zero domain identifiers in `src/`.
- **Done when:** `uv run pytest tests/schemas/` passes including all doc/hygiene checks.

## Step 3: Core Engine, Locking & 100%-Stub Integration Test
- Implement `AdapterRegistry` (with per-adapter `config_schema` validation), `SuiteResolver`, `Snapshotter` (deterministic directory SHA-256 + re-verify on resume), `EventLogger` (with `PathScrubber` and `flock` single-line append), `FeedbackFormatter` (max 15 failures, field cap, path-scrubbed), `.gitignore` auto-creation, and per-run `.locks/`.
- Implement the bounded inner loop (`auto_smoke_retries`, fall through to gate), `failure_class` derivation, resume/attempt state machine (limits vs treatment identity), and `--fork-from`.
- Implement the built-in deterministic `stub` agent.
- **Done when:** `tests/integration/test_engine_stub_integration.py` passes (create, snapshot immutability, bounded smoke retries, gate feedback, stall exit `6`, infra error exit `7`, resume with raised limits + `limits_changed` note, `--fork-from`, zero-local-paths).

## Step 4: `local_git`, `python_callable` & `python_subprocess` Adapters
- Implement `local_git` (pinned git identity, `reset_to_commit`, `diff_stats`, `init_from_commit`, `export_clean`).
- Implement `python_callable` smoke check and `python_subprocess` gate (fresh child process, allow-listed env, timeout, `scenario/v1` rules, `hooks.py` inside child process).
- **Done when:** `tests/contracts/test_{workspace,smoke,gate}_contract.py` pass for both real and stub adapters, including forced-traceback `PathScrubber` verification and env-scrub API-key isolation verification.

## Step 5: `direct_api` Agent Adapter
- Implement `direct_api` (OpenAI-compatible HTTP only, no LangChain/LangGraph, no `.env` auto-load, 6 path-jailed tools, normative prompt/`--context` order, `session_mode` defaulting to `continuous`, `remaining_tokens` guard, token normalization, `pricing.json` snapshot, `infra_error` mapping).
- **Done when:** `tests/contracts/test_agent_contract.py` passes with mocked HTTP responses covering cache normalization, `reasoning_tokens`, `served_model`, unknown-model `cost_usd=None`, `step_cap`, `token_cap`, and `infra_error`.

## Step 6: `baseline_git` & `python_ast` Metrics Collectors
- Implement both `baseline_git` (always on) and `python_ast` (per-task static analysis). Both are required before Phase 1 exit and before running any real experiment.
- **Done when:** `tests/contracts/test_metrics_contract.py` passes for both collectors (including graceful `available=False` on parse error).

## Step 7: CLI, `REPORT.md` & Offline Quickstart
- Implement all 7 CLI commands (`validate`, `inspect`, `adapters`, `schemas`, `run`, `status`, `report`) with ID regex validation, `--runs-root` precedence, mode inference, deterministic `--json`, exit codes `0-7`, stdout report summary, and atomic `REPORT.md`.
- **Done when:** Every command in the [README offline quickstart](../../README.md#offline-quickstart-no-api-key-required) runs cleanly, `agenttrial validate examples/minimal-v1` exits `0`, and all end-of-iteration checks in [AGENTS.md](../../AGENTS.md#end-of-iteration-checks-definition-of-done) pass.
