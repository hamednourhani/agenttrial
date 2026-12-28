# Reference: Schemas, Upcaster & Path Privacy

This page describes the JSON files that `agenttrial` reads and writes, how they are versioned, and how local paths are kept out of saved results. It is for suite authors who need the file formats and for contributors editing schemas, upcasters, `EventLogger`, `PathScrubber`, or provenance verification.

Authoritative for: semantics and examples (normative). The files `schemas/*/v*.schema.json` are the source of truth.

Contents:
- [1. Schema Registry & In-Memory Upcaster](#1-schema-registry--in-memory-upcaster)
- [2. The Five Schemas](#2-the-five-schemas)
- [3. `suite/v1`](#3-suitev1-language-agnostic-manifest)
- [4. `scenario/v1`](#4-scenariov1-python_subprocess-gate-input)
- [5. `provenance/v1`](#5-provenancev1-snapshotprovenancejson)
- [6. `treatment/v1`](#6-treatmentv1-treatmentsarmtreatmentjson)
- [7. `run-log/v1`](#7-run-logv1-run-logjsonl-event-stream)
- [8. Path Privacy & `PathScrubber` Invariant](#8-path-privacy--pathscrubber-invariant)

---

## 1. Schema Registry & In-Memory Upcaster

Each file format has a versioned JSON Schema, and old versions are converted ("upcast") in memory so the rest of the code only deals with the latest typed form. Every external input and persisted JSON/JSONL artifact carries `"schema_version"` (string `"1"` in v1) and validates against `schemas/<kind>/v<N>.schema.json`:

1. Read raw JSON and inspect `"schema_version"`.
2. Validate strictly against `schemas/<kind>/v<N>.schema.json`. If `"schema_version"` is a higher numeric version than the runner supports, fail fast on startup with `UnsupportedSchemaVersionError` (exit `3`) and an upgrade hint, without writing to `run-log.jsonl`.
3. Upcast in memory along `vN -> vN+1 -> ... -> latest` into the canonical typed dataclass.
4. Core, adapters, and `report/` never consume raw JSON dicts.

Tagged JSON blocks in docs use `` ```json schema=<kind>/v<N> `` so CI automatically validates every example below against the real schemas.

---

## 2. The Five Schemas

There are five schema kinds. `v1` schemas remain frozen; `treatment` provides `v2` and `v3` (`v1 -> v2 -> v3` in-memory upcasters, [ADR-0007](../adr/0007-run-log-v2-treatment-v2-and-forward-schema-guard.md), [ADR-0008](../adr/0008-treatment-v3-reasoning-effort.md)), and `run-log` provides `v2` (`v1 -> v2` upcaster).

| Schema | Path | Owner | Purpose |
| --- | --- | --- | --- |
| `suite/v1` | `schemas/suite/v1.schema.json` | Core | Language-agnostic, treatment-neutral Suite Pack manifest |
| `scenario/v1` | `schemas/scenario/v1.schema.json` | `python_subprocess` gate | Cumulative black-box scenario file format |
| `provenance/v1` | `schemas/provenance/v1.schema.json` | Core | Frozen snapshot origin + runner identity |
| `treatment/v1`, `v2`, `v3` | `schemas/treatment/v{1,2,3}.schema.json` | Core | Frozen per-arm treatment identity, optional `description` (`v2`), optional `reasoning_effort` (`v3`), and `--context` hashes |
| `run-log/v1`, `v2` | `schemas/run-log/v{1,2}.schema.json` | Core | Append-only event stream (`oneOf` 4 event types; `v2` adds HTTP timeout/retries to `task_started.limits`) |

---

## 3. `suite/v1` (Language-Agnostic Manifest)

The suite manifest describes the tasks and checks only, never the setup being tested. Rules:

- **Zero treatment fields:** no `guides`, `context`, `model`, `agent`, or caps.
- **Zero language fields in core:** no top-level `runtime` object. Each block in `smoke_check`, `gate`, and `metrics[]` requires only `{"type": "<adapter_name>"}` with `additionalProperties: true`, validated by that adapter's registered `config_schema`.
- **`metrics` is an array:** CLI `--metrics` replaces this list; `baseline_git` always runs.
- **Task ordering & IDs:** natural sort (`task_2` before `task_10`). `task_id` is the filename stem matching `^[A-Za-z0-9_-]+$`. Task prompt files and scenario files pair 1:1.

```json schema=suite/v1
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
    "expect_method": "handle",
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
    { "type": "baseline_git" },
    { "type": "python_ast" }
  ]
}
```

---

## 4. `scenario/v1` (`python_subprocess` Gate Input)

Owned by `python_subprocess`. Full evaluation semantics (`handle()` protocol, fresh instance per scenario, scalar vs container strictness, result-file verdict channel, `hooks.py` signature) are in [../adapters/python-subprocess-gate.md](../adapters/python-subprocess-gate.md).

Schema rules:

- Allowed top-level keys (`additionalProperties: false`): `schema_version` (`"1"`), `task_id`, optional `title`, `scenarios`.
- Allowed scenario keys (`additionalProperties: false`): `name` (no `:`), `steps`, optional `supersedes`, optional `max_duration_ms`, optional `run_hook` (boolean, default **`false`**, opt-in), optional `hook_args` (object passed via `ctx.hook_args`).
- Allowed step keys (`additionalProperties: false`): `request`, `expect_ok`, optional `expect_data`, optional `expect_error_code`, optional `expect_strict_int_fields`, optional `repeat` (integer; `{i}` substitutes **0-based** `0..repeat-1`).
- Every `supersedes` target must exist in a strictly earlier task.

```json schema=scenario/v1
{
  "schema_version": "1",
  "task_id": "task_02",
  "title": "Orders and error handling",
  "scenarios": [
    {
      "name": "create_and_reject_duplicate",
      "supersedes": ["task_01:legacy_ping"],
      "run_hook": true,
      "hook_args": { "skip_balance_match": false },
      "steps": [
        {
          "request": { "op": "create_item", "id": "ITEM-{i}" },
          "repeat": 2,
          "expect_ok": true,
          "expect_data": { "id": "ITEM-{i}", "qty": 0 },
          "expect_strict_int_fields": ["qty"]
        },
        {
          "request": { "op": "create_item", "id": "ITEM-0" },
          "expect_ok": false,
          "expect_error_code": "DUPLICATE_ID"
        }
      ]
    }
  ]
}
```

---

## 5. `provenance/v1` (`snapshot/provenance.json`)

Provenance records where a frozen snapshot came from and which runner version made it.

- **`sha256` (directory hash):** SHA-256 over `sorted(relpath + "\0" + file_sha256)` for the snapshot file set only. Re-verified on every resume/extend/fork; mismatch exits `5`.
- **Written last** during atomic snapshot creation; missing `provenance.json` exits `4`.
- Non-git suite directories: `git_commit: null`, `git_dirty: null`. All `sha256` fields match `^[0-9a-f]{64}$`.

```json schema=provenance/v1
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
    "version": "0.2.0",
    "git_commit": "fedcba9876543210fedcba9876543210fedcba98"
  }
}
```

---

## 6. `treatment/v1` (`treatments/<arm>/treatment.json`)

Single canonical list of **treatment identity** (frozen per arm; cannot change on resume, except `max_response_tokens` which stores the arm's initial default and may be overridden on resume via `limits_changed`). Operational limits (`max_iters`, `max_task_tokens`, `auto_smoke_retries`, `step_cap`) live on `task_started.limits`, not here.

```json schema=treatment/v1
{
  "schema_version": "1",
  "experiment_id": "my-trial",
  "arm": "guided",
  "agent": "direct_api",
  "provider": "openai-compatible",
  "base_url": "https://api.example.com/v1",
  "base_url_label": "api.example.com",
  "base_url_sha256": "6b86b273ff34fce19d6b804eff5a3f5747ada4eaa22f1d49c01e52ddb7875b4b",
  "api_key_env": "MY_PROVIDER_API_KEY",
  "model": "example-model",
  "temperature": 0.0,
  "max_response_tokens": 16384,
  "session_mode": "cold_per_task",
  "prompt_template_version": "direct_api/v1",
  "prompt_sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "tool_set_version": "direct_api_tools/v1",
  "tool_schema_sha256": "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae",
  "stub_script_sha256": null,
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
  "context_skipped": [],
  "pricing": null,
  "metrics_collectors": ["baseline_git", "python_ast"],
  "forked_from": null
}
```

Notes on individual fields:

- `api_key_env`: env var **name** only (never value), so resume can reuse it.
- `base_url_sha256`: SHA-256 of the normalized `--base-url` (distinguishes two endpoints under one host without leaking private paths).
- `context_skipped`: list of `{"label": "...", "reason": "..."}` entries skipped during folder expansion (e.g., dot-dirs).
- `model`: `string | null` (required iff `agent == "direct_api"`, `null` for `stub`).
- `temperature`: `number | null` (`null` omits the parameter for reasoning models that reject it).
- `session_mode`: `"cold_per_task"` in Phase 1 (kept in schema for forward compatibility).
- `pricing`: frozen `{"version", "host", "model", "input_uncached_per_1m", "input_cached_per_1m", "output_per_1m"}` when known, or `null` when unknown.
- `forked_from`: `null` or `{"arm", "run_id", "task_id", "commit", "inherited_task_ids"}` (`treatment/v1`-`v3`), or `{"experiment_id", "arm", "run_id", "task_id", "commit", "inherited_task_ids"}` (`treatment/v4`, where `experiment_id` is `string | null`).
- `description` (`treatment/v2`): optional `string | null` frozen arm description set via `--arm-description` (path-scrubbed before persisting; `v1` treatments upcast in memory to `null`).
- `reasoning_effort` (`treatment/v3`): optional non-empty `string | null` set via `--reasoning-effort` (`v1` and `v2` treatments upcast in memory to `null`).
- `forked_from.experiment_id` (`treatment/v4`): optional `string | null` recording the source experiment for cross-experiment `--fork-from` (`v1`-`v3` treatments upcast in memory to `null` when `forked_from` is non-`null`).

- `agent_config` (`treatment/v5`): an opaque object owned by the agent adapter ([ADR-0011](../adr/0011-adapter-owned-agent-config-and-treatment-v5.md)). `treatment/v5` removes `provider`, `base_url`, `base_url_label`, `base_url_sha256`, `api_key_env`, `temperature`, `reasoning_effort`, `prompt_template_version`, `prompt_sha256`, `tool_set_version`, `tool_schema_sha256`, `stub_script_sha256` and `pricing` from the top level; they live inside `agent_config`. The adapter publishes the JSON Schema and version (`agent_config_version`) of its config, and the engine validates it before the agent is built. `agent_config` never contains `null` values (an absent key means `null`). `agent_config_sha256` is the SHA-256 of its canonical JSON (sorted keys, compact separators). Older treatments (`v1`-`v4`) upcast in memory: every key that is not a core `v5` key moves into `agent_config`, nulls are dropped, `agent_config_version` is `"1"`.

Example `treatment/v5` record (written by `agenttrial` `v0.7.0+`):

```json schema=treatment/v5
{
  "schema_version": "5",
  "experiment_id": "my-trial",
  "arm": "guided",
  "description": null,
  "agent": "direct_api",
  "model": "example-model",
  "max_response_tokens": 16384,
  "session_mode": "cold_per_task",
  "feedback_formatter_version": "core_feedback/v1",
  "context": [],
  "context_skipped": [],
  "metrics_collectors": ["baseline_git", "python_ast"],
  "forked_from": null,
  "agent_config_version": "1",
  "agent_config": {
    "provider": "openai-compatible",
    "base_url": "https://api.example.com/v1",
    "base_url_label": "api.example.com",
    "base_url_sha256": "6b86b273ff34fce19d6b804eff5a3f5747ada4eaa22f1d49c01e52ddb7875b4b",
    "api_key_env": "MY_PROVIDER_API_KEY",
    "temperature": 0.0,
    "prompt_template_version": "direct_api/v1",
    "prompt_sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
    "tool_set_version": "direct_api_tools/v1",
    "tool_schema_sha256": "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"
  },
  "agent_config_sha256": "0000000000000000000000000000000000000000000000000000000000000000"
}
```

The field notes above describe the `v1`-`v4` top-level layout; in `v5` the same keys are read from `agent_config` (for `direct_api`: its `agent_config` schema in [../adapters/direct-api.md](../adapters/direct-api.md)).

Example `treatment/v4` record (written by `agenttrial` `v0.5.0+`):

```json schema=treatment/v4
{
  "schema_version": "4",
  "experiment_id": "my-followup",
  "arm": "pro-low",
  "description": "Cross-experiment fork test",
  "agent": "direct_api",
  "provider": "openai-compatible",
  "base_url": "https://api.example.com/v1",
  "base_url_label": "api.example.com",
  "base_url_sha256": "6b86b273ff34fce19d6b804eff5a3f5747ada4eaa22f1d49c01e52ddb7875b4b",
  "api_key_env": "MY_PROVIDER_API_KEY",
  "model": "example-model",
  "temperature": 0.0,
  "reasoning_effort": "low",
  "max_response_tokens": 16384,
  "session_mode": "cold_per_task",
  "prompt_template_version": "direct_api/v1",
  "prompt_sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "tool_set_version": "direct_api_tools/v1",
  "tool_schema_sha256": "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae",
  "stub_script_sha256": null,
  "feedback_formatter_version": "core_feedback/v1",
  "context": [],
  "context_skipped": [],
  "pricing": null,
  "metrics_collectors": ["baseline_git", "python_ast"],
  "forked_from": {
    "experiment_id": "my-baseline",
    "arm": "unguided",
    "run_id": "run-01",
    "task_id": "task_17",
    "commit": "0123456789abcdef0123456789abcdef01234567",
    "inherited_task_ids": ["task_01"]
  }
}
```

Example `treatment/v3` record (written by `agenttrial` `v0.4.0`):

```json schema=treatment/v3
{
  "schema_version": "3",
  "experiment_id": "my-trial",
  "arm": "guided-low",
  "description": "Guided arm with low reasoning effort",
  "agent": "direct_api",
  "provider": "openai-compatible",
  "base_url": "https://api.example.com/v1",
  "base_url_label": "api.example.com",
  "base_url_sha256": "6b86b273ff34fce19d6b804eff5a3f5747ada4eaa22f1d49c01e52ddb7875b4b",
  "api_key_env": "MY_PROVIDER_API_KEY",
  "model": "example-model",
  "temperature": 0.0,
  "reasoning_effort": "low",
  "max_response_tokens": 16384,
  "session_mode": "cold_per_task",
  "prompt_template_version": "direct_api/v1",
  "prompt_sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "tool_set_version": "direct_api_tools/v1",
  "tool_schema_sha256": "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae",
  "stub_script_sha256": null,
  "feedback_formatter_version": "core_feedback/v1",
  "context": [],
  "context_skipped": [],
  "pricing": null,
  "metrics_collectors": ["baseline_git", "python_ast"],
  "forked_from": null
}
```

Example `treatment/v2` record (written by `agenttrial` `v0.3.0` - `v0.3.1`):

```json schema=treatment/v2
{
  "schema_version": "2",
  "experiment_id": "my-trial",
  "arm": "guided",
  "description": "Guided arm with architecture checklist",
  "agent": "direct_api",
  "provider": "openai-compatible",
  "base_url": "https://api.example.com/v1",
  "base_url_label": "api.example.com",
  "base_url_sha256": "6b86b273ff34fce19d6b804eff5a3f5747ada4eaa22f1d49c01e52ddb7875b4b",
  "api_key_env": "MY_PROVIDER_API_KEY",
  "model": "example-model",
  "temperature": 0.0,
  "max_response_tokens": 16384,
  "session_mode": "cold_per_task",
  "prompt_template_version": "direct_api/v1",
  "prompt_sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "tool_set_version": "direct_api_tools/v1",
  "tool_schema_sha256": "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae",
  "stub_script_sha256": null,
  "feedback_formatter_version": "core_feedback/v1",
  "context": [],
  "context_skipped": [],
  "pricing": null,
  "metrics_collectors": ["baseline_git", "python_ast"],
  "forked_from": null
}
```

---

## 7. `run-log/v1` (`run-log.jsonl` Event Stream)

The run log is an append-only file with one event per line. Each line is one JSON object with `"schema_version": "1"` and `"event"` discriminator (`oneOf`):

- **`task_started`**: includes `attempt`, `base_commit`, `limits`, `runner_version`, `runner_git_commit`.
- **`iteration_finished`**: `gate_passed` and `failure_class` are **nullable** (set to `null` when aborted by `infra_error`). Includes `agent_stop_reason`, `provider_retries`, `backoff_ms` (subset of `wall_time_ms`), `smoke_retries`, `smoke_passed_final`, `smoke_kind`, `smoke_summary` (capped, scrubbed), `active_passed`, `active_total`, `failed_ids` (capped), `failures` (same capped scrubbed list fed back to the agent), `feedback_truncated` (`{"shown", "total"}` or `null`), `regression_task_ids`, `diff_stats`, normalized tokens, `reasoning_tokens`, `served_model`, `cost_usd`, `tool_calls`, `wall_time_ms`, `error` (`{"kind", "http_status", "message"}` or `null`), and `extensions` (for `direct_api`: `tool_calls_by_name`, `truncated_responses`, `files_read`, `files_edited`, `missing_paths`, `failed_tool_calls_by_name`; integer counts and `{key: count}` maps are summed when an iteration spans several agent turns).
- **`task_finished`**: `stop_reason` enum `passed | max_iters | token_cap | step_cap | context_overflow | infra_error`, `error` (`{"kind", "http_status", "message"}` or `null`), totals, and per-task `metrics`.
- **`experiment_note`**: `note_kind` enum `limits_changed | task_resumed | runner_changed | arm_forked | runner_error | free`.

```json schema=run-log/v1
{"schema_version":"1","event":"task_started","experiment_id":"my-trial","arm":"guided","run_id":"run-01","task_id":"task_01","attempt":1,"timestamp":"2026-12-24T12:00:01Z","base_commit":"0000000000000000000000000000000000000000","runner_version":"0.2.0","runner_git_commit":"fedcba9876543210fedcba9876543210fedcba98","limits":{"max_iters":10,"max_task_tokens":20000000,"auto_smoke_retries":3,"step_cap":150}}
```

```json schema=run-log/v1
{"schema_version":"1","event":"iteration_finished","experiment_id":"my-trial","arm":"guided","run_id":"run-01","task_id":"task_01","attempt":1,"iteration":1,"timestamp":"2026-12-24T12:00:25Z","agent_stop_reason":"completed","provider_retries":0,"backoff_ms":0,"smoke_retries":0,"smoke_passed_final":true,"smoke_kind":"ok","smoke_summary":"","gate_passed":true,"active_passed":2,"active_total":2,"failed_ids":[],"failures":[],"feedback_truncated":null,"regression_task_ids":[],"failure_class":null,"diff_stats":{"files_changed":2,"lines_added":48,"lines_deleted":0},"input_tokens":4200,"cached_tokens":1800,"output_tokens":620,"reasoning_tokens":null,"served_model":"example-model","cost_usd":null,"tool_calls":5,"wall_time_ms":24000,"error":null,"extensions":{"direct_api":{"tool_calls_by_name":{"write_file":2,"read_file":3}}}}
```

```json schema=run-log/v1
{"schema_version":"1","event":"task_finished","experiment_id":"my-trial","arm":"guided","run_id":"run-01","task_id":"task_01","attempt":1,"timestamp":"2026-12-24T12:00:26Z","passed":true,"stop_reason":"passed","error":null,"iterations_used":1,"regression_task_ids":[],"total_input_tokens":4200,"total_cached_tokens":1800,"total_output_tokens":620,"total_reasoning_tokens":null,"total_cost_usd":null,"total_wall_time_ms":25000,"metrics":{"baseline_git":{"available":true,"values":{"files":2,"loc":48,"commits":1},"error":null}}}
```

```json schema=run-log/v1
{"schema_version":"1","event":"experiment_note","experiment_id":"my-trial","arm":"guided","run_id":"run-01","task_id":"task_12","timestamp":"2026-12-24T12:15:00Z","note_kind":"limits_changed","message":"Raised max_task_tokens from 20000000 to 32000000 on resume.","details":{"max_task_tokens":{"old":20000000,"new":32000000}}}
```

In `run-log/v2` (written by `agenttrial` `v0.3.0+`), `task_started.limits` also records `request_timeout` (`number | null`) and `provider_retries` (`integer | null`). Mixed `v1` and `v2` lines in the same `run-log.jsonl` are supported natively (`v1` `task_started` events upcast in memory with `null` for both fields):

```json schema=run-log/v2
{"schema_version":"2","event":"task_started","experiment_id":"my-trial","arm":"guided","run_id":"run-01","task_id":"task_01","attempt":1,"timestamp":"2026-12-25T12:00:01Z","base_commit":"0000000000000000000000000000000000000000","runner_version":"0.3.0","runner_git_commit":"fedcba9876543210fedcba9876543210fedcba98","limits":{"max_iters":10,"max_task_tokens":20000000,"auto_smoke_retries":3,"step_cap":150,"request_timeout":240.0,"provider_retries":5}}
```

---

## 8. Path Privacy & `PathScrubber` Invariant

Saved results must not reveal anything about the machine they were produced on. This section is the single canonical home for the path-privacy rule:

- Workstation absolute paths (home directories, checkout prefixes, temp roots) **MUST NEVER** appear in `snapshot/provenance.json`, `treatments/`, `run-log.jsonl`, or `REPORT.md`.
- **`PathScrubber` inside `EventLogger`, `FeedbackFormatter`, and every stdlib `logging` handler** scrubs every string value (including Python tracebacks, exception text, and gate `actual` output):
  1. Replaces **both resolved and unresolved forms** (e.g., symlinked home or temp dir variants) of: workspace root -> `<WORKSPACE>`, snapshot root -> `<SNAPSHOT>`, runs root -> `<RUNS_ROOT>`, `$HOME` -> `<HOME>`, `tempfile.gettempdir()` -> `<TMP>`.
  2. Applies a **generic fallback regex** covering Unix and Windows user-home path prefixes (the hygiene check in `scripts/check.sh` ignores angle-bracketed `<placeholder>` segments).
- Workspace git commits use pinned neutral identity: `user.name = "agenttrial"`, `user.email = "agenttrial@local"`.
- Verified by an automated test that triggers a failing smoke traceback and a raising gate exception, then scans all persisted artifacts with the generic regex (not only known roots). `tests/acceptance/test_privacy_and_report_determinism.py` also injects paths, an API key, and bearer-style tokens through every channel (smoke summary, gate failures and the feedback sent back to the agent, metrics errors, agent errors, the arm description, and a crashing gate) and scans `run-log.jsonl`, `treatments/`, `snapshot/`, `.logs/`, and the generated report.
