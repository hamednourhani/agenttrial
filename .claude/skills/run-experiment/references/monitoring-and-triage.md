# Monitoring and Triage: states, warnings, exit codes, and what to tell the user

Read at steps 3 and 4. The authoritative lists are in [docs/reference/cli.md](../../../../docs/reference/cli.md) and [docs/reference/observability.md](../../../../docs/reference/observability.md); this page turns them into actions. For each event say **what it is, whether it changes how results read, and the options**, then ask before acting.

## 1. Where to look

| Source | What it shows | How |
| --- | --- | --- |
| Console (stderr) | Live progress: `HH:MM:SS LEVEL experiment arm/run task attempt iteration ...`, gate pass or fail lines, a heartbeat about every 30 seconds during long model turns | The terminal running the command |
| `agenttrial status <experiment-id> --json` | State, tasks passed and pending, tokens and cost so far, `stop_reason`, `next_action` | Poll at the agreed cadence |
| Operator log | Scrubbed tracebacks, provider status details, subprocess output tails | `<runs-root>/<experiment-id>/.logs/<arm>/<run-id>.log` |
| `run-log.jsonl` | Every iteration and task result, and recorded notes (the analysis source) | Read-only; never edit |

## 2. `status` states

| State | Meaning | Tell the user | Next |
| --- | --- | --- | --- |
| `running` | A process holds the run lock | Progress numbers; nothing to do | Wait |
| `stale` | Lock is free but the run was mid-turn (the process died or was killed) | The run stopped abnormally; its last task restarts from a clean commit | Ask, then resume |
| `stalled` | A task hit a limit (`stop_reason`) | Which task and which limit | See exit `6` |
| `infra_error` | Provider or network failure after retries | Not a model failure | See exit `7` |
| `partial` | Some tasks passed, none running (for example a `--tasks` slice) | How many remain | Ask whether to continue |
| `pending` | Nothing has run yet for this path | Not started | Start when approved |
| `passed` | All tasks of the suite passed | Done | Report |

## 3. Exit codes

| Exit | Meaning | Action |
| --- | --- | --- |
| `0` | Finished | Report the outcome; continue per mode |
| `1` | Runner bug | Show the operator log path; stop; do not retry blindly; suggest filing the log (it is path-scrubbed) |
| `2` | Bad flags, or a treatment flag on resume | Fix the command; on resume omit treatment flags |
| `3` | Suite or schema validation failed | Run `agenttrial validate <suite> --json`, fix, ask before re-running |
| `4` | Experiment, artifact, or file not found | Check `--runs-root`, the experiment id, and paths |
| `5` | Conflict: id exists, lock held, or snapshot hash mismatch | Run `agenttrial status <experiment-id> --json` first; never delete locks or snapshots by hand |
| `6` | Model stall: `max_iters`, `token_cap`, `step_cap`, or `context_overflow` | Section 4 |
| `7` | Infrastructure error: provider 5xx, rate limit exhausted, network | Section 5 |

## 4. Exit `6`: a stall is a result

1. Report the task, the stop reason, iterations and tokens used, and the last gate failure summary from the console or `status`.
2. Explain the options: leave it as a recorded stall (honest, comparable), or resume with a higher limit.
3. A raise is recorded as `limits_changed` for that task. Recommend using the same raised limit on comparable paths, or state the deviation in the write-up. Never raise limits on one path silently.
4. `context_overflow` means the prompt no longer fits the model window; a higher token cap will not help. Say so.

## 5. Exit `7`: not the model's fault

Report the provider error and how many retries were used. Offer to wait and resume the same command without treatment flags (optionally raising `--request-timeout` or `--provider-retries` if the server is slow or rate-limiting). If it repeats, suggest checking the key, the base URL, quotas, and the provider status page. Count retries and backoff time when comparing wall time between paths.

## 6. Warnings and what they mean for the results

| Warning (console) | Changes how results read? | What to tell the user |
| --- | --- | --- |
| Provider retried N times (backoff) | Wall time only | Prefer tokens and cost when comparing speed |
| Served model differs from requested | **Yes** | The provider answered with another model; mention it in the write-up; ask whether to continue |
| Pricing unknown for host and model; cost `n/a` | **Yes** (cost) | Offer prices on new paths; never total `n/a` as zero |
| `--context` entries skipped | **Yes** | Dot-directories were skipped; show which and ask if intended |
| Source suite git tree is dirty | **Yes** (provenance) | The suite had uncommitted changes; recorded as `git_dirty: true` |
| Gate feedback truncated | Slightly | The agent saw only the first failures |
| Model response truncated (`finish_reason=length`) | **Yes** | Recorded in `extensions.direct_api.truncated_responses`; if repeated, offer raising `--max-response-tokens` on resume |
| Metrics collector unavailable | Supporting only | Structure numbers missing for that task |
| Gate or smoke timeout or crash | **Yes** | Show the summary; may indicate a suite or agent code problem; ask before continuing |
| Runner or limits changed on resume | **Yes** | Recorded as notes; list them in the report |
| Lock held by another run | No | Another process uses that path; do not start a second |
| Internal runner error | **Yes** | Show the log path; the last task is incomplete |

## 7. Never do

- Delete or edit `snapshot/`, `treatments/`, `run-log.jsonl`, `.locks/`, or `.workspaces/` by hand.
- Re-run a passed task, or restart an experiment under the same id to get a better outcome.
- Start two commands for the same path and run id at once.
- Pass an API key value on a command line, or print it.
