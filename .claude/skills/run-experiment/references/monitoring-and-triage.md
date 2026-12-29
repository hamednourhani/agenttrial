# Monitoring and Triage: states, warnings, exit codes, and what to tell the user

Read at steps 3 and 4. The authoritative lists are in [docs/reference/cli.md](../../../../docs/reference/cli.md) and [docs/reference/observability.md](../../../../docs/reference/observability.md); this page turns them into actions. For each event say **what it is, whether it changes how results read, and the options**, then ask before acting.

## 1. Where to look

| Source | What it shows | How |
| --- | --- | --- |
| Progress lines (stderr) | One line per finished task, warnings, the last line `done: N task(s) finished` or the reason it stopped | The terminal running the command |
| `agenttrial status --runs-root <dir> --experiment <id>` | State per run | Poll at the agreed cadence |
| `runs/<arm>/<run>/results/record.jsonl` | One line per stage execution: status, summary, seconds, usage, check code | Read-only; never edit |
| `runs/<arm>/<run>/results/tasks/<task>/<stage>/.../log.txt` | What a stage printed (scrubbed) | Read-only |

## 2. `status` states

| State | Meaning | Tell the user | Next |
| --- | --- | --- | --- |
| `created` | The run exists, nothing ran | Not started | Start when approved |
| `running` | A live process holds the run lock | Progress; nothing to do | Wait |
| `partial` | Some tasks done, stopped between tasks (for example a `--tasks` slice) | How many remain | Ask whether to continue |
| `interrupted` | Stopped inside a task (the process died or was killed) | The last task restarts from its start | Resume |
| `stalled` | A task used all its rounds without a pass, or a stage error stopped its loop | Which task | See exit `6` |
| `finished` | Every task and phase is done | Done ("done" is not "good") | Report |

## 3. Exit codes

| Exit | Meaning | Action |
| --- | --- | --- |
| `0` | Done | Report the outcome; continue per mode |
| `1` | Unexpected error | Show the message; stop; do not retry blindly |
| `2` | Bad usage (a reversed `--tasks` range, a flag that cannot combine) | Fix the command |
| `3` | Invalid suite, blueprint or arm (also from `build`) | Run `agenttrial validate <suite> --blueprint <folder>`, fix, ask before re-running |
| `4` | Experiment or file not found, or a `run` before `build` | Check `--runs-root`, `--experiment`, and paths; if it was never built, run `agenttrial build` first |
| `5` | Conflict: exists, locked by a live process, suite or arm changed, finished range, or an experiment from 0.x | Run `agenttrial status` first; never delete locks or snapshots by hand |
| `6` | A task stalled | Section 4 |
| `7` | Infrastructure: a stage crashed or timed out, or Docker, git or an image is missing | Section 5 |

## 4. Exit `6`: a stall is a result

1. Report the task, the number of rounds used, and the last gate summary (`results/tasks/<task>/gate/.../result/result.json`).
2. Explain the options: leave it as a recorded stall (honest, comparable), or resume with a higher `--max-rounds`.
3. A raise is a deviation. Recommend using the same limit on comparable arms, or state the deviation in the write-up. Never raise limits on one arm silently.
4. A task that stopped on a brake (`RT_BRAKE_TOKEN_CAP`, `RT_BRAKE_TASK_TIMEOUT`) is also a recorded result, not a failure of the model; say which brake.

## 5. Exit `7`: not the model's fault

Report which stage and which cause (`RT_TIMEOUT`, `RT_CRASH`, `RT_RESULT_MISSING`, `RT_RESULT_INVALID`, or a preflight `REQUIREMENT`). Fix machine problems (start Docker, run `agenttrial build`, free disk), then resume the same command without changed treatment flags. A provider error inside the agent stage is reported by the stage as `error` and retried per the stage's `retry` setting; if it repeats, suggest checking the key, the base URL, quotas, and the provider status page.

## 6. Warnings and what they mean for the results

| Warning | Changes how results read? | What to tell the user |
| --- | --- | --- |
| `network is 'bridge'` for the agent stage | No (expected) | The agent stage needs the network to reach the provider; the checks stages have none |
| `receives AGENT_API_KEY from the host environment` | No | The key is passed by name into the agent container only |
| A stage on the `host` environment (`unenforced`) | **Yes** | The host enforces nothing: that stage can read and write anything this user can, whatever its lists say. Propose a container environment; do not run a stage that executes a model or generated code on the host |
| A stage retried (`RT_TIMEOUT`, error) | Wall time and cost | Say how many attempts each stage used |
| Pricing flags missing; cost `n/a` | **Yes** (cost) | Offer prices on new arms; never total `n/a` as zero |
| `not_scanned` finding (symlink, binary, very large file) | Supporting | A file could not be scrubbed; say which kind |
| Resume with a changed limit | **Yes** | List it as a deviation |
| Lock held by a live process | No | Another process uses that run; do not start a second |

## 7. Never do

- Delete or edit `snapshot/`, `arms/`, `runs/`, or `.locks/` by hand.
- Re-run a finished task, or start a new experiment id to get a better outcome.
- Start two commands for the same arm and run id at once.
- Pass an API key value on a command line, or print it.
