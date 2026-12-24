# ADR-0006: Operator Observability & No Silent Degradation

- **Status:** Accepted
- **Date:** 2026-12-24

## Context
Longitudinal runs can last hours across multiple arms and shells. Silent execution between start and finish makes it impossible to distinguish a slow turn from a hang, and swallowed provider retries, HTTP error text, truncated gate feedback, or skipped context entries distort how results are interpreted.

## Decision
1. **Four observability channels with one decision rule:**
   - `run-log.jsonl`: schema-validated facts that change how a result is interpreted.
   - **Console (stderr):** live progress, warnings, errors, 30s heartbeat, and final summary. (`stdout` holds results and `--json` only.)
   - **Operator log (`.logs/<arm>/<run_id>.log`, gitignored):** always-DEBUG diagnostic log (scrubbed tracebacks, HTTP status/request IDs, subprocess tails). Never read by `report`.
   - **Run state (`.locks/<arm>/<run_id>.state.json`):** atomic stage/heartbeat metadata so `status` reports `running`, `stale`, or last `stop_reason` without a daemon.
   - *Rule:* If it changes how a result should be read, it goes in `run-log.jsonl` (and on the console). Nothing affecting interpretation may exist only in the operator log.
2. **No silent degradation (Principle 10):** Every caught error maps to a typed outcome and a logged warning or error. Provider retries/backoff, `ErrorInfo`, capped gate `failures`, `feedback_truncated`, `smoke_kind`/`smoke_summary`, `context_skipped`, and `runner_error` notes are persisted in `run-log/v1` / `treatment/v1`.
3. **Stdlib `logging` + scrubbed handlers:** No `print` outside the CLI output module (`ruff` `T20`). No swallowed exceptions (`ruff` `BLE001`, `S110`, `S112`, `TRY`). Attach `PathScrubber` as a logging filter on every handler; never log secrets, `Authorization` headers, or prompt/completion bodies by default (opt-in `--log-http` writes redacted bodies).

## Consequences & Trade-Offs
- **Pros:** Operators can see live health and diagnose stalls immediately; analysts never miss retries, truncations, or skipped inputs; `--json` stdout stays clean for scripts and skills.
- **Cons:** Slightly larger `run-log.jsonl` events and a small local `.logs/` directory (gitignored).

## Revisit When
Only if a Phase 2+ multi-process runner requires structured log shipping or a live `status --watch` TUI.
