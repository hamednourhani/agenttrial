# Reference: CLI Commands, Flags & Exit Codes

> **Status:** Normative
> **Read this when:** Adding/changing CLI commands, flags, ID validation, `--json` output, or exit codes.
> **Source of truth:** This file (until `src/agenttrial/cli.py` is implemented and `--help` becomes canonical).

---

## 1. Identifier & Storage Rules

### Identifier Validation Regex
`--experiment-id`, `--arm`, and `--run-id` all become directory or lock filenames. Every identifier MUST match:

```text
^[a-z0-9][a-z0-9._-]{0,63}$
```

Any violation exits with code `2` before creating files.

### Runs Root Precedence
1. `--runs-root <path>` CLI flag
2. `$AGENTTRIAL_RUNS_ROOT` environment variable
3. `./agenttrial_runs` in the current working directory

At startup and completion, the CLI echoes the resolved `experiment_id`, runs root, and resume command.

---

## 2. Exit Codes

| Code | Meaning |
| --- | --- |
| `0` | Success (all requested tasks passed, or read/validate command succeeded) |
| `1` | Unexpected internal error |
| `2` | Invalid CLI usage, invalid ID, unsupported `session_mode`, or binary/non-UTF-8 `--context` file |
| `3` | Suite or schema validation failure (`suite.json`, `scenario/v1`, path containment, `supersedes`, `hooks.py` syntax) |
| `4` | Missing required artifact or unknown experiment/arm/task |
| `5` | Conflict or integrity mismatch (ID already exists on create, snapshot `sha256` mismatch, treatment identity mismatch on resume, or run lock held) |
| `6` | Model stall (task stopped with `max_iters`, `token_cap`, or `step_cap`; resumable) |
| `7` | Infrastructure error (provider HTTP 5xx, rate limit, network drop; resumable, not a model stall) |

---

## 3. Command Reference

All read/inspection commands support deterministic `--json` output.

| Command | Arguments / Key Flags | Purpose | `--json` |
| --- | --- | --- | --- |
| `validate` | `<suite_path>` | Validate `suite.json`, `scenario/v1` files, natural sort, 1:1 pairing, `supersedes` earlier-task rule, path containment, and `hooks.py` syntax (zero LLM calls) | Yes |
| `inspect` | `<suite_path>` | Print canonical resolved `SuiteSpec`, ordered tasks, and required adapters | Yes |
| `adapters` | (none) | List registered adapters per contract (`workspace`, `agent`, `smoke_check`, `gate`, `metrics`) | Yes |
| `schemas` | (none) | List supported schema versions (`suite`, `scenario`, `provenance`, `treatment`, `run-log`) | Yes |
| `run` | See §4 | Create a new experiment (`--suite`), resume/extend an existing one (`--experiment-id`), or fork a new arm (`--fork-from`) | Optional |
| `status` | `<experiment_id>` | Show provenance, arms, completed/pending tasks, active stalls, and infra errors | Yes |
| `report` | `<experiment_id>` | Print per-arm/per-task summary (or `--json`) to stdout AND atomically write `<experiment_id>/REPORT.md` | Optional |

---

## 4. `agenttrial run` Mode Inference & Flags

### Mode Inference
- **`--suite` present -> CREATE mode:** fails with exit `5` if `--experiment-id` already exists. Freezes `snapshot/` once.
- **`--suite` absent -> RESUME / EXTEND / FORK mode:** requires `--experiment-id`; fails with exit `4` if missing. Reads exclusively from frozen `snapshot/`.
  - If `(arm, run_id)` already exists: verifies treatment identity matches `treatments/<arm>.json` (exit `5` on mismatch), allows changed limits (emits `limits_changed`), and resumes from the first non-passed task.
  - If `--fork-from` is supplied: creates a new arm from the source arm's passed-task commit and runs from the next task onward.

### Flags

**Experiment & selection:**
- `--runs-root <path>` - override runs storage root
- `--suite <path>` - local Suite Pack path (CREATE mode)
- `--require-clean` - fail if source suite git repo has uncommitted changes (CREATE mode)
- `--experiment-id <id>` - explicit ID (auto-generates `exp_<unique_id>` if omitted in CREATE mode)
- `--arm <name>` - arm name (required)
- `--run-id <id>` - replicate ID (default `run-01`)
- `--tasks <range>` - optional task slice, e.g. `task_01..task_10` (default: all remaining tasks in natural order)
- `--fork-from <arm>[:<run_id>][@<task_id>]` - branch a new arm from a passed task commit

**Treatment identity (locked per arm on resume):**
- `--agent <name>` - agent adapter (Phase 1: `direct_api` or `stub`)
- `--base-url <url>` - OpenAI-compatible base URL (for `direct_api`)
- `--api-key-env <ENV_VAR>` - name of env var holding API key (default `OPENAI_API_KEY`; secret value never stored)
- `--model <model>` - model identifier
- `--temperature <float>` - sampling temperature (default `0.0`)
- `--max-response-tokens <int>` - per-response output token cap (default `8192`)
- `--session-mode {continuous,cold_per_task}` - default `continuous` (no forced memory wipe unless `cold_per_task` is passed)
- `--context <path>` - **repeatable** file or folder path (copied in CLI order into `treatments/<arm>/context/`; folders skip dot-dirs, expand in sorted relative path order, reject binary/non-UTF-8 with exit `2`)
- `--metrics <list>` - comma-separated collector names overriding `suite.json` (`baseline_git` always runs)
- `--price-input-uncached`, `--price-input-cached`, `--price-output` - optional USD-per-1M-token overrides

**Operational limits (logged on `task_started.limits`, changeable on resume):**
- `--max-iters <int>` - max outer iterations per task (default `5`)
- `--max-task-tokens <int>` - total input+output token budget per task (default `8000000`)
- `--auto-smoke-retries <int>` - max smoke-fix retries per iteration (default `3`)
- `--step-cap <int>` - max tool-loop steps per agent turn (default `60`)

---

## 5. `agenttrial report` Behavior

`agenttrial report <experiment_id>` reads `provenance.json`, `treatments/*.json`, and `run-log.jsonl` (never live workspaces):
- Prints a concise **per-arm and per-task summary** directly to stdout (pass/fail, attempts, iterations, tokens, cost or `n/a`, regressions/MTTR, structural metrics, and any `experiment_note` events such as `limits_changed`).
- Lists K replicates individually with **zero cross-run averaging** and **zero pre-judged pass/fail labels**.
- Atomically writes `<runs_root>/<experiment_id>/REPORT.md` (temp file + rename), leaving any user-authored `README.md` untouched.
- With `--json`, emits the exact same structured summary to stdout for scripts or agent skills.
