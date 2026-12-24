# Reference: Schemas, Upcaster & Path Privacy

> **Status:** Normative until PR #2 commits `schemas/*/v1.schema.json`, then schema files are the source of truth and this file keeps semantics and examples only.
> **Read this when:** Adding/editing JSON Schemas, upcasters, `EventLogger`, `PathScrubber`, or provenance verification.
> **Source of truth:** This file (pre-PR #2), then `schemas/*/v1.schema.json`.

---

## 1. Schema Registry & In-Memory Upcaster

All external inputs and persisted JSON/JSONL artifacts carry `"schema_version"` and validate against committed JSON Schemas under `schemas/<kind>/v<N>.schema.json`:

1. Read raw JSON and inspect `"schema_version"`.
2. Validate strictly against `schemas/<kind>/v<N>.schema.json`.
3. Upcast in memory along `vN -> vN+1 -> ... -> latest` into the canonical typed dataclass.
4. Core, adapters, and `report/` never consume raw JSON dicts.

Phase 1 implements only `v1` schemas, with a minimal ~20-line upcaster chain verified by a simulated `v2` test in `tests/schemas/`.

---

## 2. The Five Schemas

| Schema | Path | Owner | Purpose |
| --- | --- | --- | --- |
| `suite/v1` | `schemas/suite/v1.schema.json` | Core | Language-agnostic, treatment-neutral Suite Pack manifest |
| `scenario/v1` | `schemas/scenario/v1.schema.json` | `python_subprocess` gate | Cumulative black-box scenario file format |
| `provenance/v1` | `schemas/provenance/v1.schema.json` | Core | Frozen snapshot origin + runner identity |
| `treatment/v1` | `schemas/treatment/v1.schema.json` | Core | Frozen per-arm treatment identity + `--context` hashes |
| `run-log/v1` | `schemas/run-log/v1.schema.json` | Core | Append-only event stream (`oneOf` 4 event types) |

---

## 3. `suite/v1` (Language-Agnostic Manifest)

Key rules:
- **Zero treatment fields:** no `guides`, `context`, `model`, `agent`, or token caps.
- **Zero language-specific fields in core:** there is **no** top-level `runtime` object. Each capability block (`smoke_check`, `gate`, and each item in `metrics[]`) requires only `{"type": "<adapter_name>"}` with `additionalProperties: true`. `AdapterRegistry` validates the block against that adapter's registered `config_schema`.
- **`metrics` is an array:** lists suite-recommended collectors (`[{"type": "python_ast"}]`). CLI `--metrics` replaces this list; `baseline_git` is always included.
- **Task ordering & IDs:** `tasks.order` is natural sort (`task_2` before `task_10`). `task_id` is the filename stem matching `^[A-Za-z0-9_-]+$`. Task prompt files and scenario files must pair 1:1.

```json
{
  "schema_version": "1",
  "suite_id": "minimal-v1",
  "title": "Minimal toy fixture suite",
  "standing_brief": "standing_brief.md",
  "tasks": {
    "dir": "tasks",
    "order": "natural"
  },
  "smoke_check": {
    "type": "python_callable",
    "package_name": "app",
    "target": "app:create_system",
    "timeout_seconds": 30
  },
  "gate": {
    "type": "python_subprocess",
    "package_name": "app",
    "target": "app:create_system",
    "scenarios_dir": "scenarios",
    "timeout_seconds": 30,
    "invariant_hook": null
  },
  "metrics": [
    { "type": "baseline_git" }
  ]
}
```

---

## 4. `scenario/v1` (`python_subprocess` Gate Input)

Owned by the `python_subprocess` adapter. Full semantics (strict type equality, exact dict key sets, `repeat` with `{i}`, `supersedes`, `passed` rule, `max_duration_ms`, and `hooks.py` invocation) are documented in [../adapters/python-subprocess-gate.md](../adapters/python-subprocess-gate.md).

Top-level fields:
- `schema_version`: `"1"` (required)
- `task_id`: string matching the paired task file stem
- `scenarios`: non-empty array of `{name, steps, supersedes?, max_duration_ms?, skip_hook?}`
  - Scenario ID is `"{task_id}:{name}"`; `name` MUST NOT contain `:`.
  - Every `supersedes` entry must reference an existing scenario in an **earlier** task.
  - Each step has `{request, expect_ok, expect_data?, expect_error_code?, expect_strict_int_fields?, repeat?}`.

---

## 5. `provenance/v1` (`snapshot/provenance.json`)

Decouples suite identity from runner identity.

- **`sha256` (directory hash):** SHA-256 over `sorted(relpath + "\0" + file_sha256)` for the **snapshot file set only** (excludes `reference/` and `tests/`). Re-verified on every resume, extend, or fork; mismatch exits `5`.
- **Non-git suite directories:** `git_commit: null`, `git_dirty: null`.
- Pattern for all `sha256` fields across every schema: `^[0-9a-f]{64}$`.

```json
{
  "schema_version": "1",
  "experiment_id": "quickstart-demo",
  "created_at": "2026-12-24T12:00:00Z",
  "suite": {
    "suite_id": "minimal-v1",
    "suite_schema_version": "1",
    "git_commit": "0123456789abcdef0123456789abcdef01234567",
    "git_dirty": false,
    "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  },
  "runner": {
    "name": "agenttrial",
    "version": "0.1.0",
    "git_commit": "fedcba9876543210fedcba9876543210fedcba98"
  }
}
```

---

## 6. `treatment/v1` (`treatments/<arm>.json`)

Captures the frozen **treatment identity** of one arm (cannot change on resume). Operational limits (`max_iters`, `max_task_tokens`, `auto_smoke_retries`, `step_cap`) are NOT part of treatment identity; they are logged on every `task_started.limits`.

```json
{
  "schema_version": "1",
  "experiment_id": "my-trial",
  "arm": "guided",
  "agent": "direct_api",
  "provider": "openai-compatible",
  "base_url_label": "api.example.com",
  "model": "example-model",
  "temperature": 0.0,
  "max_response_tokens": 8192,
  "session_mode": "continuous",
  "prompt_template_version": "direct_api/v1",
  "tool_set_version": "direct_api_tools/v1",
  "feedback_formatter_version": "core_feedback/v1",
  "context": [
    {
      "order": 1,
      "label": "AGENTS.md",
      "snapshot_path": "treatments/guided/context/001_AGENTS.md",
      "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
      "bytes": 1420
    }
  ],
  "pricing": null,
  "metrics_collectors": ["baseline_git", "python_ast"],
  "forked_from": null
}
```

Notes:
- `pricing`: when known, stores the exact frozen rates `{"version": "...", "input_uncached_per_1m": ..., "input_cached_per_1m": ..., "output_per_1m": ...}`. When unknown, `null` (never guessed; no secrets stored).
- `base_url_label`: host/label only, never credentials or query strings.
- `context`: preserves exact CLI order and relative subfolders under `treatments/<arm>/context/`; records 64-hex `sha256` and `bytes` for every file.
- `forked_from`: `null` or `{"arm": "...", "run_id": "...", "task_id": "...", "commit": "..."}`.

---

## 7. `run-log/v1` (`run-log.jsonl` Event Stream)

Each line is one JSON object with `"schema_version": "1"` and `"event"` discriminator (`oneOf`):

1. **`task_started`**
   - Core: `experiment_id`, `arm`, `run_id`, `task_id`, `attempt` (1-based), `timestamp`, `base_commit`, `runner_version`, `runner_git_commit`.
   - `limits`: `{"max_iters", "max_task_tokens", "auto_smoke_retries", "step_cap"}`.
2. **`iteration_finished`**
   - Core: `experiment_id`, `arm`, `run_id`, `task_id`, `attempt`, `iteration`, `timestamp`.
   - Smoke & Gate: `smoke_retries`, `smoke_passed_final`, `gate_passed`, `active_passed`, `active_total`, `failed_ids` (capped), `regression_task_ids`, `failure_class` (`null` if passed).
   - Churn (for blast radius / MTTR): `diff_stats` (`files_changed`, `lines_added`, `lines_deleted`).
   - Telemetry: `input_tokens`, `cached_tokens`, `output_tokens`, `reasoning_tokens`, `served_model`, `cost_usd`, `tool_calls`, `wall_time_ms`.
   - `extensions`: namespaced per-adapter dict (recommended key: `tool_calls_by_name`).
3. **`task_finished`**
   - Core: `experiment_id`, `arm`, `run_id`, `task_id`, `attempt`, `timestamp`.
   - Outcome: `passed`, `stop_reason` (`passed | max_iters | token_cap | step_cap | infra_error`), `iterations_used`, `regression_task_ids`.
   - Totals: `total_input_tokens`, `total_cached_tokens`, `total_output_tokens`, `total_reasoning_tokens`, `total_cost_usd` (`null` if any iteration cost is `null`), `total_wall_time_ms`.
   - `metrics`: `{collector_name: {available, values, error}}` (per-task collectors including `baseline_git` and `python_ast`).
4. **`experiment_note`**
   - `experiment_id`, `arm` (`null` if experiment-wide), `run_id` (`null` if experiment-wide), `task_id` (`null` if not task-scoped), `timestamp`.
   - `note_kind`: strict enum `limits_changed | task_resumed | runner_changed | free`.
   - `message`: human-readable summary (path-scrubbed).
   - `details`: structured object (e.g., old/new limits for `limits_changed`).

---

## 8. Path Privacy & `PathScrubber` Invariant

This is the single canonical home for the path-privacy rule:

- Workstation absolute paths (user home directories, checkout prefixes, temp roots) **MUST NEVER** appear in `snapshot/provenance.json`, `treatments/`, `run-log.jsonl`, or `REPORT.md`.
- **`PathScrubber` inside `EventLogger` (and `FeedbackFormatter`)** scrubs every string value - including Python tracebacks, exception messages, and gate `actual` output - replacing:
  - workspace root -> `<WORKSPACE>`
  - snapshot root -> `<SNAPSHOT>`
  - runs root -> `<RUNS_ROOT>`
  - `$HOME` -> `<HOME>`
  - `tempfile.gettempdir()` -> `<TMP>`
- Workspace git commits use pinned neutral identity: `user.name = "agenttrial"`, `user.email = "agenttrial@local"`.
- Verified by an automated test that triggers both a failing smoke traceback and a raising gate exception, then asserts zero local paths appear anywhere in persisted artifacts.
