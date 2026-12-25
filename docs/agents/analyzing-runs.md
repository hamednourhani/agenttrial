# Playbook: Analyzing Runs Honestly (For Analysts & Their AI Assistants)

This playbook explains how to read the results of an experiment and describe them honestly, using `run-log.jsonl`, `treatment.json`, `provenance.json`, and `REPORT.md`. It is for analysts and their AI assistants, and it is also printed by `agenttrial guide analysis`.

---

## 1. Know the Key Files in `<runs_root>/<experiment_id>/`

- `snapshot/provenance.json` - suite SHA-256, `git_commit`, `git_dirty`, runner version.
- `treatments/<arm>/treatment.json` - frozen treatment identity, `context` hashes/bytes, `context_skipped`, `pricing`, `forked_from`.
- `run-log.jsonl` - event stream (`task_started`, `iteration_finished`, `task_finished`, `experiment_note`).
- `REPORT.md` - deterministic summary (never reads `.logs/`; leaves human `README.md` untouched).

---

## 2. Run Quick Queries (`jq`)

These `jq` queries answer common questions straight from `run-log.jsonl`:

```bash
# Total tokens, cost-known count, and retries per (arm, run_id) from iteration_finished
jq -s 'map(select(.event=="iteration_finished"))
  | group_by([.arm,.run_id])
  | map({arm:.[0].arm, run:.[0].run_id, iters:length,
         in_tok:(map(.input_tokens)|add), out_tok:(map(.output_tokens)|add),
         retries:(map(.provider_retries)|add), backoff_ms:(map(.backoff_ms)|add),
         unknown_cost:(map(select(.cost_usd==null))|length)})' run-log.jsonl

# All protocol notes (limits_changed, arm_forked, runner_changed, runner_error)
jq 'select(.event=="experiment_note") | {task_id, note_kind, message}' run-log.jsonl

# Regression episodes per arm/task
jq 'select(.event=="iteration_finished" and (.regression_task_ids|length)>0)
  | {arm, run_id, task_id, attempt, iteration, regression_task_ids}' run-log.jsonl
```

---

## 3. Follow the Honest Interpretation Rules

Apply these rules whenever you summarize or compare results:

1. **Sum costs from `iteration_finished`, not only `task_finished`:** Killed or failed attempts still spent real tokens and money.
2. **Task pass/fail status is the latest `task_finished`**, including all prior attempt counts.
3. **`cost_usd: null` means unknown, never `$0`:** Report cost as `n/a` when any iteration cost is `null`.
4. **List K replicates individually:** Never silently average across runs; `n=1` is a single baseline observation, not a general verdict.
5. **Surface confounds explicitly:** Always call out `limits_changed`, `runner_changed`, `arm_forked`, `runner_error`, `git_dirty: true`, `context_skipped`, and `feedback_truncated` notes.
6. **Forked arms do not include inherited prefix cost:** Mention `Forked from <arm> at <task>` whenever comparing a forked arm against a from-scratch arm.
7. **Separate provider backoff from agent time:** Subtract `backoff_ms` from `wall_time_ms` before blaming an arm for latency caused by HTTP 429/5xx retries.
8. **Check `served_model` drift:** Flag any case where the provider returned a different model identifier than requested.
9. **Primary vs supporting metrics:** Judge outcomes on black-box pass/fail, extension cost (tokens, cost, iterations, wall time), and regression/MTTR risk; treat `python_ast` structural metrics as supporting evidence, not the gate.
