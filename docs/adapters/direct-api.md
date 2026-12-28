# Adapter: `direct_api` (`Agent`)

## Overview

`direct_api` is the `Agent` adapter that talks to a model over an OpenAI-compatible chat-completions HTTP API and lets it edit the workspace through six file tools. It is the agent that does the coding in a real run. You care about it when you choose a provider and model, set credentials, or want to know exactly what the model is sent and how cost and tokens are counted.

> **Status:** Normative. Implemented in `src/agenttrial/adapters/direct_api.py`. The Protocol signature lives in [../reference/contracts.md](../reference/contracts.md).

## 1. Transport, Credentials & Retry Policy

How requests are sent, which credentials are used, and what happens on errors:

- **OpenAI-compatible chat-completions HTTP only** (covers OpenAI, DeepSeek, OpenRouter, and Gemini's OpenAI-compatible endpoint).
- **No LangChain, no LangGraph**, and no multi-SDK provider matrix.
- **`--api-key-env` is required whenever `--base-url` is provided** (exit `2` if omitted; prevents accidentally sending `OPENAI_API_KEY` to a third-party host). The env var **name** (never value) is stored in `treatment.json` so resume can reuse it.
- **No `.env` auto-loading** from the current working directory.
- **Protocol policy:** native function calling, sequential tool calls (no parallel tool calls in Phase 1), non-streaming responses, `240s` default per-request timeout (`--request-timeout`).
- **Retry/backoff:** up to `5` default retries (`--provider-retries`) with exponential backoff (1s, 2s, 4s + jitter) on HTTP `429`, HTTP `5xx`, and transient network errors before returning `AgentResult(stop_reason="infra_error")`.
- **Context overflow:** HTTP `400` context-length-exceeded errors map to `AgentResult(stop_reason="context_overflow")` (exit `6`, resumable stall - not exit `1` or `infra_error`).

## 2. Reproducibility Knobs & Asset Hashing

Settings that make a run repeatable, and the checks that stop them drifting silently:

- Treatment identity is stored in `treatments/<arm>/treatment.json` (canonical list: [../reference/schemas.md §6](../reference/schemas.md#6-treatmentv1-treatmentsarmtreatmentjson)).
- **`temperature`**: default `0.0`; `null` omits the parameter from the request payload (for reasoning models that reject it).
- **`reasoning_effort`**: optional non-empty string (`--reasoning-effort`); sent in the Chat Completions payload only when configured and omitted when `null` (leaving provider defaults unchanged).
- **Committed prompt & tool schema assets:** The `direct_api/v1` preamble and tool JSON schemas live as versioned asset files under `src/agenttrial/adapters/assets/`. Their SHA-256 digests (`prompt_sha256`, `tool_schema_sha256`) are recorded in `treatment.json` and pinned by a CI test so silent edits without a version bump fail CI.
- **`step_cap`** (default `150` model responses plus their tool calls per turn) lives on `task_started.limits`.

### Frozen settings (`agent_config`)

`direct_api` owns its settings. They are stored in `treatments/<arm>/treatment.json` under `agent_config` (version `1`, [ADR-0011](../adr/0011-adapter-owned-agent-config-and-treatment-v5.md)): `provider`, `base_url`, `base_url_label`, `base_url_sha256`, `api_key_env`, `temperature`, `reasoning_effort`, `prompt_template_version`, `prompt_sha256`, `tool_set_version`, `tool_schema_sha256` and `pricing`. The registry validates them against the adapter's schema (`AGENT_CONFIG_SCHEMA` in `direct_api.py`) before the agent is built; a bad key or type fails with `E_VALIDATION_FAILED`. `model` and `max_response_tokens` stay in the core treatment.

## 3. Normative System Prompt & `--context` Assembly Order

This section fixes exactly what the model sees, so every arm gets the same structure.

The **system** message is assembled deterministically, separated by `\n\n---\n\n`:

1. Committed `direct_api/v1` preamble (states tool usage and that no shell/test runner is available).
2. `standing_brief.md` (if present in the Suite Pack).
3. Each block from `--context` in exact CLI flag order (folders expand in sorted POSIX relative path order, skipping dot-dirs), prefixed with `## Context: <relative_label>\n\n`.

User turns carry `request.prompt` (`kind="task"`, `kind="gate_feedback"`, or `kind="smoke_feedback"`).

## 4. Session Behavior & Logging

When the model's conversation history is kept or reset, and what is logged:

- Phase 1 uses **`session_mode = "cold_per_task"`** only: `direct_api` starts a fresh message history whenever `(task_id, attempt)` changes, and preserves history across iterations within that same `(task_id, attempt)`.
- Logs via `logging.getLogger("agenttrial.adapters.direct_api")` (never `print`); records `provider_retries` and `backoff_ms` on `ExecutionTelemetry` and populates `ErrorInfo` on `infra_error` / `context_overflow`.

## 5. Six Pure Workspace Tools

The model edits code only through these tools. The table lists what each does and its numeric caps.

These 6 tools belong **only** to `direct_api` (future external CLI agents use their own native tools). There is **no** agent-visible `smoke_check` tool in Phase 1.

| Tool | Behavior & Exact Numeric Caps |
| --- | --- |
| `read_file` | Reads UTF-8 file content with optional line range (`start_line`, `end_line`); default window `250` lines, hard cap `32 KB` |
| `write_file` | Creates/overwrites a UTF-8 file inside the workspace (creates parent dirs) |
| `edit_file` | Exact-match string replacement; fails cleanly if target is missing or ambiguous |
| `list_files` | Lists workspace files in sorted relative order (skips `.git/`, `__pycache__/`); max `500` entries |
| `delete_file` | Deletes a single file inside the workspace |
| `search_files` | Python `re` regex search across workspace text files; max `50` matches, `200`-char line cap |

All tool paths are strictly path-jailed inside `workspace_path`; any `../` or symlink escaping the workspace returns a structured tool error.

## 6. Telemetry, Tokens & Pricing

What is measured per turn, and how tokens and cost are reported:

- Normalizes token counts so `input_tokens` **always includes `cached_tokens`** (`cached_tokens <= input_tokens`).
- Captures `reasoning_tokens` (when reported) and `served_model`.
- Populates `extensions["direct_api"]["tool_calls_by_name"]` and `extensions["direct_api"]["truncated_responses"]` (count of responses ending with `finish_reason="length"`).
- Populates per-path tool counters in `extensions["direct_api"]` (always on, no flag):
  - `files_read`: `{path: count}` of successful `read_file` calls.
  - `files_edited`: `{path: count}` of successful `write_file`, `edit_file`, and `delete_file` calls.
  - `missing_paths`: `{path: count}` of paths that did not exist when a tool used them (`file not found` / `directory not found`, and the path does not exist at all), for example a stale file named by a guide or map. A file passed where a directory is expected (such as `search_files` on `pkg/core.py`) counts only as a failed call.
  - `failed_tool_calls_by_name`: `{tool: count}` of every call that returned `ok: false`.
  - Paths are workspace-relative POSIX keys (`./a/../b.py` becomes `b.py`). Absolute or escaping paths are recorded as `<outside-workspace>`, never verbatim. Each map holds at most `1000` paths; the rest are counted under `<other>`.
- `pricing.json` is keyed by **`(host, model)`** (overridable via `--price-*`) and copied into `treatment.json`. Unknown `(host, model)` pairs produce `cost_usd = None` (reported as `n/a`, never `$0`).
- Respects `remaining_tokens`: returns `stop_reason = "token_cap"` before starting another API call once budget is exhausted.
