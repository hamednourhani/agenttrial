# Interpreting Results Honestly

Read at step 5, when the runs finish. The tool reports facts and applies no verdicts. Your job is to help the user read them accurately and write them up without overclaiming.

Sources: `agenttrial report` (writes `REPORT.md` per run), `agenttrial status`, and `results/record.jsonl` for deeper questions. Files and fields: [docs/reference/observability.md](../../../../docs/reference/observability.md); queries: [docs/agents/analyzing-runs.md](../../../../docs/agents/analyzing-runs.md).

## 1. Reading rules

1. **List replicates individually.** Never average runs together and never present one run as typical. Show each arm and replicate side by side.
2. **One run is a baseline.** Say "in this run" rather than "arm A is better".
3. **Unknown cost is not zero.** `n/a` means the pricing was unknown; do not total it as `$0` or compare it with a priced arm.
4. **Stalls are results.** A task that stopped on a limit (`max_rounds`, a token or time brake) is a recorded outcome. Report it with its stop reason. Do not drop it or retry until it passes.
5. **Infrastructure errors are not model failures.** A stage error, timeout or machine problem (exit `7`) is resumable and separate from a stall (exit `6`). Say which one happened.
6. **Totals include failed attempts.** Cost and tokens sum every round, including attempts that were later resumed. Usage is self-reported by the stage.
7. **Do not add verdicts the tool did not compute.** No "significant", "wins", or "proves" without replicates and without stating what was measured.

## 2. Recorded deviations are confounds

The runner keeps no notes file; read the run itself and state each of these and its effect on comparability:

| What you see | What it means for comparison |
| --- | --- |
| A different `--max-rounds` or `--max-task-tokens` on a resume | The run had different limits for part of it; say which task and the old and new values |
| `results/stalled/` exists | A task was restarted after a stall; cost includes the earlier attempt |
| Attempt 2 or more of a stage in `record.jsonl` | A retry happened (see its `check` code) |
| `--fork-from` in the arm or run | The run started from another run's code; inherited tasks and their cost belong to the source |
| An `error` status or `RT_*` code | Treat that task as incomplete, not as a failure of the model |

## 3. Questions to ask of the data

- **Cost to extend:** tokens and cost per task over the sequence; do later tasks get more expensive, and does the curve differ by arm?
- **First-try rate:** how often round 1 passed.
- **Regressions:** rounds where scenarios from earlier tasks failed, and how many rounds until they were repaired.
- **Stalls:** where, and with which reason.
- **Overhead:** input tokens attributable to context (an arm whose treatment adds a context file pays for it every turn).
- **Structure:** the metrics stage numbers (file count, size, complexity) as supporting evidence only. Never use them to say an arm "passed" or "failed".

## 4. Write-up structure

1. **Question and hypothesis** (from `EXPERIMENT.md`).
2. **Setup:** suite name and snapshot hash, arms and what differs, model and endpoint label, limits, number of replicates, dates.
3. **Results:** a table per arm and replicate (tasks passed, stalls with reasons, rounds, tokens, cost or `n/a`, regressions).
4. **Notes and deviations:** every recorded note and its effect.
5. **Caveats:** replicate count, unknown costs, provider behavior, domain scope (a single small in-process Python domain does not generalize to other kinds of systems).
6. **What this does not show.**
7. **Next experiment:** one changed variable.

Keep language descriptive. If the user wants a stronger claim than the data supports, say what additional runs would be needed.
