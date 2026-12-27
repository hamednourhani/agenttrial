# Reference: Operator Observability & No Silent Degradation

This page explains where `agenttrial` reports information while it runs (console, log files, run state) and which problems must never be hidden. It is for operators watching a run and for anyone implementing logging, console progress, `.logs/`, `.state.json`, or `status`.

Authoritative for: operator observability and the no-silent-degradation rules (normative). See [ADR-0006](../adr/0006-operator-observability-and-no-silent-degradation.md) and, for persisted field definitions, [schemas.md](schemas.md).

---

## 1. Four Channels & Decision Rule

Output goes to four separate channels, each with a different audience. The decision rule below the table says which channel a given piece of information belongs in.

| Channel | Audience | Contents | Stability |
| --- | --- | --- | --- |
| `run-log.jsonl` | Analysts, `report`, agents | Typed facts affecting result interpretation | Contract (`run-log/v1, v2`) |
| **Console (`stderr`)** | Operator watching now | Live progress, warnings, errors (`-v` adds DEBUG + 30s heartbeat) | Human text |
| **Operator log (`.logs/<arm>/<run_id>.log`)** | Debugging later | Always-DEBUG diagnostics including 30s heartbeat (gitignored, deletable) | Diagnostic only |
| **Run state (`.locks/<arm>/<run_id>.state.json`)** | `agenttrial status` | Current stage/PID/heartbeat (no paths) | Internal |

**Decision rule:** *If it changes how a result should be read, it goes in `run-log.jsonl` (and also on the console). If an operator needs it now or only to debug the runner, it goes to the console and operator log. Nothing may exist only in the operator log if it affects interpretation.*

---

## 2. Console Contract (`stderr`)

The console is what an operator sees live. Its rules:

- **`stdout` is for results and `--json` only.** All logs, progress lines, and warnings go to `stderr`.
- Flags: `-v/--verbose` (DEBUG on console), `-q/--quiet` (warnings/errors only), `--log-level`. Honor `NO_COLOR`; auto-disable color on non-TTY.
- Context prefix on every line: `HH:MM:SS <LEVEL> <experiment_id> <arm>/<run_id> <task_id> a<attempt> i<iter> ...` (populated via `contextvars`, so adapters need no extra args).
- **30s heartbeat** during long agent turns: logs `agent turn <N>s elapsed` at **`DEBUG`** level (captured in `.logs/<arm>/<run_id>.log` and shown on console with `-v/--verbose`, inheriting the full `<experiment_id> <arm>/<run_id> <task_id> a<attempt> i<iter>` context prefix via `contextvars.copy_context()`).

Example normal run console output (default `INFO` level):

```text
agenttrial run: experiment_id=my-trial arm=guided run_id=run-01 runs_root=./runs
21:14:50 INFO  my-trial guided/run-01 start: 3 tasks, 0 passed, next task_01
21:16:28 INFO  my-trial guided/run-01 task_01 a1 i1 gate PASS 13/13 (1 iter, $0.0239, 97.6s)
21:18:06 INFO  my-trial guided/run-01 task_02 a1 i1 gate PASS 17/17 (1 iter, $0.0232, 97.6s)
21:19:25 INFO  my-trial guided/run-01 task_03 a1 i1 gate PASS 20/20 (1 iter, $0.0191, 78.5s)
agenttrial done: exit_code=0 next='agenttrial report my-trial --runs-root ./runs'
my-trial guided/run-01: passed (tasks_passed=3)
```

With `-v/--verbose` (or in `.logs/<arm>/<run_id>.log`), the 30s heartbeat appears with the full run context:

```text
21:15:20 DEBUG my-trial guided/run-01 task_01 a1 i1 agent turn 30s elapsed
21:15:50 DEBUG my-trial guided/run-01 task_01 a1 i1 agent turn 60s elapsed
```

Example console output with retries, a smoke failure, a gate pass, and finally an infrastructure error:

```text
12:00:00 INFO  my-trial guided/run-01 start: 37 tasks, 11 passed, resuming task_12 a2 (limits_changed: max_task_tokens 8000000 -> 16000000)
12:03:10 WARN  my-trial guided/run-01 task_12 a2 i1 provider retry 1/3: HTTP 429 (backoff 1.2s)
12:03:25 WARN  my-trial guided/run-01 task_12 a2 i1 smoke FAIL (boot_syntax) -> retrying 1/3
12:03:40 INFO  my-trial guided/run-01 task_12 a2 i1 gate FAIL 41/44, class=regression, failed: task_03:credit_shared (+2 more) -> retrying iter 2/5
12:04:18 INFO  my-trial guided/run-01 task_12 a2 i2 gate PASS 44/44 (2 iters, $0.0181, 33.1s)
12:09:55 ERROR my-trial guided/run-01 task_12 a2 i3 provider error HTTP 503 after 3 retries -> infra_error (exit 7). Resume: agenttrial run --experiment-id my-trial --arm guided
```

---

## 3. Operator Log File (`.logs/<arm>/<run_id>.log`)

The operator log is a debugging aid for later, not part of the results. Its rules:

- Auto-ignored by `<experiment>/.gitignore`. Written with stdlib `logging` only at DEBUG level.
- Records: scrubbed runner tracebacks, HTTP statuses and `x-request-id`, rate-limit headers, subprocess output tails, lock waits, scrubber hit counts.
- **Never logs** API keys, `Authorization` headers, prompts, or completions by default. Opt-in `--log-http` writes redacted JSONL exchanges (one JSON object per HTTP call, scrubbed by `PathScrubber`, no `Authorization` headers or API keys) to `.logs/<arm>/<run_id>.http.jsonl`.
- Installs `PathScrubber` as a logging filter on **every** handler.
- `agenttrial report` never reads `.logs/`.

---

## 4. Live Run State (`.locks/<arm>/<run_id>.state.json`)

A small state file lets `agenttrial status` tell whether a run is alive. It is atomically rewritten at each stage transition:
`{"pid": 12345, "started_at": "...", "task_id": "task_12", "attempt": 2, "iteration": 1, "stage": "agent_turn", "updated_at": "..."}` (zero paths).

`agenttrial status` combines the `flock` state (the file lock held by a live run) and `.state.json` to report one of these states:
- **`running`**: lock held, recent `updated_at`.
- **`stale`**: state file says running, lock is free (process died).
- **`partial`**: at least one task passed and some tasks remain pending.
- **`pending`**: no tasks have passed yet and tasks remain pending.
- Otherwise: last task `stop_reason` (`passed`, `stalled`, `infra_error`).

---

## 5. No Silent Degradation Table

Each row below is a way a run can degrade (a retry, a skipped file, an unknown price, and so on). The table shows where each one must be surfaced, so nothing happens silently. Every row maps to a fault-injection test in Step 3b:

| Degradation | Console | Operator log | Run log / Treatment |
| --- | --- | --- | --- |
| Provider 429/5xx retried | WARN per retry | status, request id, backoff | `provider_retries`, `backoff_ms` |
| Provider failure after retries | ERROR + resume cmd | scrubbed body (capped) | `error`, `stop_reason="infra_error"` |
| Context-length HTTP 400 | ERROR (exit 6) | message | `error`, `stop_reason="context_overflow"` |
| `served_model != --model` | WARN once | both names | `served_model` |
| Pricing unknown for `(host, model)` | WARN at start (`n/a`) | - | `pricing: null` |
| Metrics collector unavailable | WARN per task | exception | `metrics.<name>.error` |
| Gate feedback truncated | INFO line | counts | `feedback_truncated` |
| Model response truncated (`finish_reason=length`) | WARN per response | warning line | `extensions.direct_api.truncated_responses` |
| Gate or smoke timeout/crash | ERROR per iter | output tail (scrubbed) | `failures` / `smoke_kind` |
| `--context` entries skipped | WARN at start | list | `treatment.context_skipped` |
| Source suite dirty | WARN at create | - | `git_dirty: true` |
| Limits/runner changed, fork, resume | INFO | - | `experiment_note` |
| Lock held by another run | ERROR naming holder | - | - |
| Runner internal exception (exit 1) | ERROR + log path | full scrubbed traceback | `experiment_note(note_kind="runner_error")` |
