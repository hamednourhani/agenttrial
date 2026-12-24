# Adapter: `direct_api` (`Agent`)

> **Status:** Normative
> **Read this when:** Implementing or testing `src/agenttrial/adapters/direct_api.py`.
> **Source of truth:** Protocol signature in [../reference/contracts.md](../reference/contracts.md).

---

## 1. Transport & Dependencies

- **OpenAI-compatible chat-completions HTTP only** (covers OpenAI, DeepSeek, OpenRouter, and Gemini's OpenAI-compatible endpoint).
- **No LangChain, no LangGraph**, and no multi-SDK provider matrix.
- Configured via `--base-url <url>` and `--api-key-env <ENV_VAR>` (default `OPENAI_API_KEY`). Secret values are never accepted on the CLI or persisted in outputs; only `base_url_label` (host/label) is stored in `treatments/<arm>.json`.
- **No `.env` auto-loading** from the current working directory.

## 2. Reproducibility Knobs

Recorded in `treatments/<arm>.json` (treatment identity):
- `provider`: `"openai-compatible"`
- `base_url_label`: host/label derived from `--base-url` (no credentials or query params)
- `temperature`: default `0.0`
- `max_response_tokens`: default `8192`
- `session_mode`: `"continuous"` (default) or `"cold_per_task"` (opt-in)
- `prompt_template_version`: `"direct_api/v1"`
- `tool_set_version`: `"direct_api_tools/v1"`
- `pricing`: frozen snapshot from `pricing.json` (or `--price-*` overrides), or `null` when unknown

Recorded in `task_started.limits` (changeable on resume):
- `step_cap`: max tool-loop steps inside a single turn (default `60`). Stops runaway tool loops before they consume the full task token cap.

## 3. Normative System Prompt & `--context` Assembly Order

Every adapter MUST document how it renders `standing_brief` and `context_blocks`. For `direct_api`, the **system** message is assembled deterministically in this exact order, separated by `\n\n---\n\n`:

1. Fixed `direct_api/v1` preamble (states workspace tool usage and that no shell/test runner is available).
2. `standing_brief.md` (if present in the Suite Pack).
3. Each block from `--context` in exact order:
   - Repeat order follows the exact sequence of `--context` CLI flags.
   - Folder arguments expand in sorted POSIX relative path order (skipping dot-directories such as `.git`).
   - Each block is prefixed with `## Context: <relative_label>\n\n`.

User turns carry `request.prompt` (task prompt on `kind="task"`, `FeedbackFormatter` text on `kind="gate_feedback"`, or neutral smoke error on `kind="smoke_feedback"`).

## 4. Session Behavior

- In `"continuous"` mode (default), `direct_api` keeps one in-memory message history across turns (no forced reset between tasks).
- In `"cold_per_task"` mode (explicit opt-in), `direct_api` clears message history whenever `task_id` changes while keeping history across iterations of the same `task_id`.

## 5. Six Pure Workspace Tools

These 6 tools belong **only** to `direct_api` (future external CLI agents such as Claude Code or Codex use their own native tools). There is **no** agent-visible `smoke_check` tool in Phase 1.

| Tool | Behavior & Truncation |
| --- | --- |
| `read_file` | Reads UTF-8 file content with optional line range (`start_line`, `end_line`), capped to prevent context blow-up |
| `write_file` | Creates/overwrites a file inside the workspace (creates parent dirs) |
| `edit_file` | Exact-match string replacement; fails cleanly if target is missing or ambiguous |
| `list_files` | Lists workspace files in sorted relative order, skipping `.git/` and `__pycache__/` |
| `delete_file` | Deletes a single file inside the workspace |
| `search_files` | Substring/regex search across workspace text files, capped match count and line length |

All tool paths are strictly path-jailed inside `workspace_path`; any `../` or symlink escaping the workspace returns a structured tool error without touching the filesystem.

## 6. Telemetry, Tokens, Pricing & Errors

- Normalizes token counts so `input_tokens` **always includes `cached_tokens`** (`cached_tokens <= input_tokens`).
- Captures `reasoning_tokens` (when reported) and `served_model` (from response payload).
- Populates `extensions["direct_api"]["tool_calls_by_name"]` (recommended key surfaced by `iteration_finished`).
- Looks up rates in `pricing.json` (overridable via `--price-*`) and copies used rates into `treatments/<arm>.json`. Unknown provider/model combinations produce `cost_usd = None` (reported as `n/a`, never `$0`).
- Respects `remaining_tokens`: stops the turn with `stop_reason = "token_cap"` before starting another API call once the remaining task budget is exhausted.
- Maps HTTP 5xx, rate-limit exhaustion, and network/timeout errors to `AgentResult(stop_reason="infra_error", infra_error=...)` (runner exit `7`, resumable).
