# Interpreting Results Honestly

Read at step 5, when the runs finish. The tool reports facts and applies no verdicts. Your job is to help the user read them accurately and write them up without overclaiming.

Sources: `agenttrial report <id>` (also written to `REPORT.md`), `agenttrial report <id> --json`, `agenttrial status <id> --json`, and the event stream `run-log.jsonl` for deeper questions. Field definitions: [docs/reference/schemas.md](../../../../docs/reference/schemas.md) (run-log section) and [docs/reference/cli.md](../../../../docs/reference/cli.md) (report section).

## 1. Reading rules

1. **List replicates individually.** Never average runs together and never present one run as typical. Show each arm and replicate side by side.
2. **One run is a baseline.** Say "in this run" rather than "arm A is better".
3. **Unknown cost is not zero.** `n/a` means the pricing was unknown; do not total it as `$0` or compare it with a priced arm.
4. **Stalls are results.** A task that stopped on a limit (`max_iters`, `token_cap`, `step_cap`, `context_overflow`) is a recorded outcome. Report it with its stop reason. Do not drop it or retry until it passes.
5. **Provider errors are not model failures.** A provider or network error (exit `7`) is resumable and separate from a model stall. Say which one happened.
6. **Totals include failed attempts.** Cost and tokens sum every iteration, including attempts that were later resumed.
7. **Do not add verdicts the tool did not compute.** No "significant", "wins", or "proves" without replicates and without stating what was measured.

## 2. Recorded notes are confounds

Print every `experiment_note` from the report and state its effect on comparability:

| Note | What it means for comparison |
| --- | --- |
| `limits_changed` | The arm ran under different limits for part of the run; say which task and the old and new values |
| `task_resumed` | A task was retried after a stop (attempt 2 or more); cost includes the earlier attempt |
| `runner_changed` | The runner version changed between attempts |
| `arm_forked` | The arm started from another arm's code; inherited tasks and their cost belong to the source arm |
| `runner_error` | The run ended abnormally; treat the last task as incomplete |

## 3. Questions to ask of the data

- **Cost to extend:** tokens and cost per task over the sequence; do later tasks get more expensive, and does the curve differ by arm?
- **First-try rate:** how often iteration 1 passed.
- **Regressions:** iterations where scenarios from earlier tasks failed, and how many iterations until they were repaired.
- **Stalls:** where, and with which reason.
- **Overhead:** input tokens attributable to context (the arm with `--context` pays them every turn).
- **Structure:** `python_ast` numbers (file count, size, complexity, duplication) as supporting evidence only. Never use them to say an arm "passed" or "failed".

## 4. Write-up structure

1. **Question and hypothesis** (from `EXPERIMENT.md`).
2. **Setup:** suite id and snapshot hash, arms and what differs, model and endpoint label, limits, number of replicates, dates.
3. **Results:** a table per arm and replicate (tasks passed, stalls with reasons, iterations, tokens, cost or `n/a`, regressions).
4. **Notes and deviations:** every recorded note and its effect.
5. **Caveats:** replicate count, unknown costs, provider behavior, domain scope (a single small in-process Python domain does not generalize to other kinds of systems).
6. **What this does not show.**
7. **Next experiment:** one changed variable.

Keep language descriptive. If the user wants a stronger claim than the data supports, say what additional runs would be needed.
