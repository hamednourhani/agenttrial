# Playbook: Analyzing Runs Honestly (For Analysts & Their AI Assistants)

How to read an experiment and describe it honestly. Start with `agenttrial report`, then use the files below for detail. Layout reference: [what a run records](../reference/observability.md); a guided tour: [read the results](../how-to/read-the-results.md).

## 1. The key files in `<runs-root>/<experiment>/`

- `provenance.yaml` - file hashes of the snapshot, tool version.
- `arms/<arm>/treatment.yaml` - the frozen treatment (model, base URL, prices, context files).
- `runs/<arm>/<run>/results/record.jsonl` - one line per stage execution: `unit` (task), `stage`, `try`, `attempt`, `status`, `summary`, `seconds`, `usage` (self-reported, or "not reported"), `cause`, `check`.
- `runs/<arm>/<run>/results/tasks/<task>/<stage>/.../result/result.json` - what the stage wrote, including its `details`.
- `runs/<arm>/<run>/REPORT.md` - per task: tries, how the last loop stage ended, the first passing try, and every number the stages reported (for example tokens, cost, regressions).
- `code/<arm>/<run>/` - the agent's final code.

## 2. Quick queries

```bash
# Tokens and tries per task from the agent stage
jq -s 'map(select(.event=="stage" and .stage=="agent"))
  | group_by(.unit)
  | map({task:.[0].unit, tries:length,
         tokens_in:(map(.usage.tokens_in? // 0)|add), tokens_out:(map(.usage.tokens_out? // 0)|add)})' \
  runs/<arm>/<run>/results/record.jsonl

# Every stage that ended in error, with its check code
jq 'select(.event=="stage" and .status=="error") | {unit, stage, check, cause, summary}' \
  runs/<arm>/<run>/results/record.jsonl
```

## 3. Say it honestly

- **n=1 is a sample, not a rate.** Report runs separately; never average away a stall.
- **A stall is a result.** Say which task, how many tries, and what the last feedback was.
- **Infrastructure errors are not task failures.** Report them separately and re-run.
- **"done" is not "good".** The runner finished; the gate verdict is in the report.
- **Usage is self-reported** by the stage; a cost appears only when the arm sets all three `PRICE_*` settings.
- **Name what differed.** Arms should differ in one thing; if they differ in more, say so.
- **Nulls and negatives stay in.** No labels like "better" in the recorded files; interpretation belongs in your write-up.
