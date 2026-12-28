# Reference: CLI Commands, Flags & Exit Codes

This page is the lookup reference for the `agenttrial` command line: which commands exist, what flags `run` accepts, what each exit code means, and what the `--json` output looks like. It is for people using the CLI and for anyone changing it.

Authoritative for: CLI commands, flags, ID validation, `--json` output shapes, and exit codes (normative). The code in `src/agenttrial/cli.py` and `--help` are the source of truth.

Contents: [1. Identifier & Storage Rules](#1-identifier--storage-rules), [2. Exit Codes](#2-exit-codes), [3. Command Reference & `--json` Shapes](#3-command-reference----json-shapes), [4. `agenttrial run`](#4-agenttrial-run-mode-inference--flags), [5. `agenttrial report`](#5-agenttrial-report--mttr-definition).

---

## 1. Identifier & Storage Rules

Names you choose for experiments, arms, and runs become directory names, so they are restricted. `--experiment-id`, `--arm`, and `--run-id` MUST match:

```text
^[a-z0-9][a-z0-9._-]{0,63}$
```

Violations exit `2` before creating files.

The runs root is the directory where experiments are stored. It is resolved in this order (first match wins):
1. `--runs-root <path>`
2. `$AGENTTRIAL_RUNS_ROOT`
3. `./agenttrial_runs`

The CLI keeps its output channels separate. At startup and completion, the CLI writes the resolved `experiment_id`, runs root, and next/resume command (including `--runs-root` when explicitly supplied) to **`stderr`**. On exit `0`, completion prints `next='agenttrial report ...'`; on non-zero exit (`6`/`7`), it prints `resume='agenttrial run ...'`. **`stdout` is strictly reserved for command results and `--json` output.** See [observability.md](observability.md) for console format and operator logs.

---

## 2. Exit Codes

Every command ends with one of these exit codes. Codes `6` and `7` are resumable: the run can be continued later with the same command.

| Code | Meaning |
| --- | --- |
| `0` | Success |
| `1` | Unexpected internal error |
| `2` | Invalid CLI usage, invalid ID, treatment flag supplied on resume, missing `--api-key-env` with `--base-url`, missing `--model` with `direct_api`, missing `--stub-script` with `stub`, or binary/non-UTF-8 `--context` file |
| `3` | Suite or schema validation failure (`suite.json`, `scenario/v1`, path containment, `supersedes`, `hooks.py` syntax, or a file requiring a newer `agenttrial` schema version) |
| `4` | Missing required artifact, incomplete snapshot (missing `provenance.json`), or unknown experiment/arm/task |
| `5` | Conflict or integrity mismatch (ID already exists on create, snapshot `sha256` mismatch, treatment mismatch on resume, or lock held) |
| `6` | Model stall (`max_iters`, `token_cap`, `step_cap`, or `context_overflow`; resumable) |
| `7` | Infrastructure error (HTTP 5xx, rate-limit exhaustion, network drop; resumable, not a model stall) |

---

## 3. Command Reference & `--json` Shapes

The table lists each command, its arguments, and whether it supports `--json` for machine-readable output.

| Command | Arguments | Purpose | `--json` |
| --- | --- | --- | --- |
| `validate` | `<suite_path>` | Validate `suite.json`, `scenario/v1`, natural sort, 1:1 pairing, `supersedes`, path containment, `hooks.py` syntax | Yes |
| `inspect` | `<suite_path>` | Print canonical resolved `SuiteSpec`, ordered tasks, and required adapters | Yes |
| `adapters` | (none) | List registered adapters per contract | Yes |
| `schemas` | (none) or `show <kind>` | List supported schema versions, or print a bundled JSON Schema to stdout | Yes |
| `guide` | `{using,suites,analysis}` | Print packaged user/agent playbook to stdout (works without cloning repo) | No |
| `run` | See §4 | Create (`--suite`), resume/extend (`--experiment-id`), or fork (`--fork-from`) | Optional |
| `status` | `<experiment_id>` | Show provenance, arms, completed/inherited/pending tasks, stalls, and infra errors | Yes |
| `report` | `<experiment_id>` | Print per-arm/per-task summary (or `--json`) AND atomically write `REPORT.md` | Optional |

The shapes below show what each command prints with `--json`. Compact `--json` output shapes (locked by golden tests in `tests/integration/`):
- `validate`: `{"valid": true, "suite_id": "...", "task_count": 2, "errors": []}`
- `inspect`: `{"suite_id": "...", "tasks": ["task_01", "task_02"], "adapters": {"smoke_check": "python_callable", "gate": "python_subprocess", "metrics": ["baseline_git"]}}`
- `adapters`: `{"workspace": ["local_git"], "agent": ["direct_api", "stub"], "smoke_check": ["python_callable"], "gate": ["python_subprocess"], "metrics": ["baseline_git", "python_ast"]}`
- `schemas`: `{"suite": ["1"], "scenario": ["1"], "provenance": ["1"], "treatment": ["1", "2", "3"], "run-log": ["1", "2"]}`
- `status`: `{"experiment_id": "...", "suite_sha256": "...", "arms": [{"arm": "...", "run_id": "...", "description": null, "state": "running", "passed": 10, "inherited": 0, "pending": 0, "next_task": null, "input_tokens": 12000, "output_tokens": 800, "cost_usd": 0.0123, "stop_reason": null, "next_action": "wait"}]}` (`state`: `running | stale | stalled | infra_error | partial | pending | passed`; `next_action` includes `--runs-root` when explicitly supplied)
- `report`: `{"experiment_id": "...", "arms": [...], "tasks": [...], "notes": [...]}` (matches `REPORT.md` data)
- `run`: `{"ok": true, "experiment_id": "...", "arm": "...", "run_id": "...", "outcome": "passed", "tasks_passed": 2, "exit_code": 0}` (on exit `6`/`7`, includes `"error": {"code": "E_STALLED" | "E_INFRA_ERROR", "message": "...", "hint": "..."}` alongside the outcome fields)
- **Invalid suite exception (`validate --json`, exit `3`):** returns `{"valid": false, "suite_id": ..., "task_count": ..., "errors": [{"code": "...", "path": "...", "message": "..."}]}` so callers can inspect every structured issue.
- **Failure shape (other commands with `--json`, written to `stdout`):** `{"ok": false, "exit_code": 5, "error": {"code": "E_LOCK_HELD", "message": "...", "hint": "..."}}` (stable error codes include `E_BAD_USAGE`, `E_TREATMENT_FROZEN`, `E_VALIDATION_FAILED`, `E_NOT_FOUND`, `E_ALREADY_EXISTS`, `E_DIRTY_SUITE`, `E_SNAPSHOT_MISMATCH`, `E_LOCK_HELD`, `E_STALLED`, `E_INFRA_ERROR`, `E_INTERNAL`).

---

## 4. `agenttrial run` Mode Inference & Flags

`run` has no explicit mode flag. It decides what to do from the flags you pass:

- **`--suite` present -> CREATE mode:** fails with exit `5` if `--experiment-id` already exists. Atomically writes `snapshot/` with `provenance.json` last.
- **`--suite` absent -> RESUME / EXTEND / FORK mode:** requires `--experiment-id` (exit `4` if missing or snapshot incomplete, except when creating a brand-new experiment via cross-experiment `--fork-from <source_exp>/...`, which clones the verified source `snapshot/` automatically).
  - Existing `(arm, run_id)`: loads frozen treatment identity directly from `treatments/<arm>/treatment.json` (**never re-reads live `--context` files**). Supplying **any treatment flag** on resume is **rejected outright with exit `2`** (`E_TREATMENT_FROZEN`: "treatment is frozen; omit these flags"). Optional flags accepted on resume are the operational limits (`--max-iters`, `--max-task-tokens`, `--max-response-tokens`, `--auto-smoke-retries`, `--step-cap`, `--request-timeout`, `--provider-retries`), `--tasks`, and `--api-key-env`.
  - `--fork-from [<source_exp>/]<arm>[:<run_id>][@<task_id>]`: clones the source arm's workspace at a passed task commit (same experiment or cross-experiment; preserving git history; source lock must be free; source `suite_sha256` must match), writes `treatments/<new_arm>/treatment.json` (`treatment/v5` with `forked_from.experiment_id`), and stays readable standalone if the source experiment is later removed.

### Key Flags

Treatment flags describe the setup being tested (agent, model, context). They are set when an arm is created and then frozen. Operational limit flags only cap how much work a run may do, so they can be changed on resume.

- `--runs-root <path>`, `--suite <path>`, `--require-clean`, `--experiment-id <id>`, `--arm <name>`, `--run-id <id>` (default `run-01`), `--tasks <range>` (e.g., `task_01..task_10`), `--fork-from [<source_exp>/]<arm>[:<run_id>][@<task_id>]`.
- Treatment flags (required only when creating a **new** arm; locked thereafter):
  - `--arm-description <text>` (optional short human description of the arm, frozen in `treatment.json`, path-scrubbed, and shown in `REPORT.md`, `report --json`, and `status --json`)
  - `--agent {direct_api,stub}`
  - `--stub-script <path>` (required iff `--agent stub`)
  - `--base-url <url>` (for `direct_api`)
  - `--api-key-env <ENV_VAR>` (**required whenever `--base-url` is given**, no default; env var name stored in `treatment.json` so resume can reuse it)
  - `--model <model>` (required iff `--agent direct_api`; `null` for `stub`)
  - `--temperature <float>` (default `0.0`; pass `none` to omit for models rejecting temperature)
  - `--reasoning-effort <level>` (optional provider-neutral string sent on Chat Completions requests only when set, e.g. `low`, `medium`, `high`, `none`, `max`; omitted when unset; frozen treatment flag rejected on resume)
  - `--context <path>` (repeatable; skips dot-dirs and logs them in `context_skipped`, sorted relative paths inside folders, rejects binary/non-UTF-8 with exit `2`)
  - `--metrics <list>` (comma-separated override; `baseline_git` always runs)
  - `--price-input-uncached`, `--price-input-cached`, `--price-output` (optional USD/1M overrides)
- Logging flags (all output goes to `stderr`; see [observability.md](observability.md)):
  - `-v / --verbose` (DEBUG on console), `-q / --quiet` (warnings/errors only), `--log-level <level>`, `--log-http` (opt-in redacted JSONL HTTP wire log in `.logs/<arm>/<run_id>.http.jsonl`)
- Operational limit flags (logged on `task_started.limits` or `experiment_note(limits_changed)`, changeable on resume). Defaults are intentionally generous safety nets for multi-file runs - tighten them on demand for budget-sensitive experiments (for example `--max-iters 3 --max-task-tokens 2000000`):
  - `--max-iters <int>` (default `10`)
  - `--max-task-tokens <int>` (default `20000000`)
  - `--max-response-tokens <int>` (default `16384`; initial default stored on `treatment.json`, overrides on resume emit a `limits_changed` note)
  - `--auto-smoke-retries <int>` (default `3`; `0` skips smoke check entirely)
  - `--step-cap <int>` (default `150` model responses + their tool calls per turn)
  - `--request-timeout <float>` (default `240.0` seconds per HTTP request; optional on start and resume)
  - `--provider-retries <int>` (default `5` retries on 429/5xx/network errors; optional on start and resume)

---

## 5. `agenttrial report` & MTTR Definition

`report` reads the run log and prints a summary, and also writes `REPORT.md`. Details of what it computes (MTTR is defined below):

- Sums tokens and cost across **all `iteration_finished` events** (so mid-attempt crashes never silently drop completed iterations' cost). Task pass/fail status uses the latest `task_finished`.
- **MTTR definition** (computed per regression episode): iterations, tokens, cost (`n/a` if any iteration cost is `null`), and wall time elapsed from the first iteration containing a regression (`scenario.task_id != current_task_id`) to the first subsequent iteration with zero regressions. Episode start and end include attempt numbers (`<task_id> a<attempt> i<iteration>` in `REPORT.md`, plus `start_attempt`/`end_attempt` in `--json`).
- Lists K replicates individually with zero cross-run averaging and zero pre-judged labels.
- For forked arms, prints `Forked from <arm> at <task>` and lists the new arm's own tasks honestly.
- **Terminal output readability:** groups tasks under each arm, formats tokens as comma-separated `in/cached/out`, shows non-empty regressions per task, and collapses contiguous `pending` tasks into a single summary line (for example, `... (35 pending: task_03..task_37)`).
- **File permissions:** `REPORT.md`, `provenance.json`, and `treatment.json` are atomically written with mode `0644`, and `snapshot/` with mode `0755`.
- **Byte-identical determinism:** `REPORT.md` contains no generation timestamp and no local absolute paths; regenerating from an unchanged log produces identical bytes.
