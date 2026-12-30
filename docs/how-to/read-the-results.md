# How to read the results

This page shows where the results of an experiment are, what the report says, and how to look deeper. The examples come from the free starter experiment of the [quick start](../start/quickstart.md).

## 1. Is it finished?

```bash
agenttrial status \
  --runs-root ~/runs \
  --experiment try-01
```

```
stub:run-01 finished, 2 of 2 tasks done
wrong:run-01 stalled task_01 (loop-1 try 3), 0 of 2 tasks done
```

One line per run: `<arm>:<run>`, its state, and how many tasks finished.

| State | Meaning |
| --- | --- |
| `created` | the run exists but no task has started |
| `running` | a process is working on it now |
| `partial` | some tasks are done; it stopped between tasks (for example after a `--tasks` range) |
| `interrupted` | it stopped in the middle of a task (Ctrl-C, a crash, a machine problem) |
| `stalled` | a task used all its tries without a pass |
| `finished` | every task is done |

Anything but `finished` and `running` can be continued: see [resume a run](resume-a-run.md).

## 2. The report

```bash
agenttrial report \
  --runs-root ~/runs \
  --experiment try-01
```

It writes `runs/<arm>/<run>/REPORT.md` for every run. The one for `stub:run-01`:

```
Tasks finished: 2
Stalled: False  Stop reason: -

| unit    | tries | last loop stage ended | first pass | steps |
| task_01 | 2     | pass                  | 2          | 2     |
| task_02 | 1     | pass                  | 1          | 1     |

Totals: steps 3
```

| Column | Meaning |
| --- | --- |
| `unit` | the task |
| `tries` | how many tries of the outer loop the task used |
| `last loop stage ended` | the status of the last stage that ran inside a loop for this task (`pass`, `fail`, `error`, `skipped`) |
| `first pass` | the try in which the outer loop passed, or `-` if it never did |
| other columns | numbers the stages reported about themselves, added up per task, one column per name (for example `steps`, `tokens_in`, `tokens_out`, `cost`, `regressions`) |

The tool knows no stage and no number by meaning: it adds up whatever the stages report, by name. What each number means is in the blueprint's README (for the Python blueprint, `regressions` is the count of earlier tasks' hidden checks that failed again). A `-` means no stage reported that number for that task.

## 3. The files

```
~/runs/try-01/
  snapshot/                 the frozen suite and blueprint
  arms/<arm>/               the frozen arm folders
  runs/<arm>/<run>/
    REPORT.md               the report
    plan.txt                the plan that was shown before the run
    state.yaml              where the run is
    results/record.jsonl    one line per event, in order
    results/tasks/<task>/<stage>/...   what each stage wrote, its log
  code/<arm>/<run>/         the code the stages wrote, ready to read
```

The full list is in [what a run records](../reference/observability.md#3-what-lands-on-disk).

## 4. Look deeper with `record.jsonl`

Every stage run is a line with `"event": "stage"`:

```json
{"event": "stage", "unit": "task_01", "stage": "gate", "try": 1, "attempt": 1,
 "status": "fail", "summary": "0 of 1 answers right", "seconds": 0.061,
 "usage": "not reported", "check": null, "cause": null, "loop": "loop-1"}
```

`status` and `summary` are the stage's own words. `check` is set only when the runner itself had to say something (for example `RT_TIMEOUT` when the stage took too long). With [jq](https://jqlang.org/) (optional; the file is plain JSON lines, so any language can read it) you can ask questions:

```bash
cd ~/runs/try-01/runs/stub/run-01

# every stage run of task_01, in order
jq -c 'select(.event=="stage" and .unit=="task_01") | {try, stage, status, summary}' results/record.jsonl

# every stage that ended in error, and why
jq -c 'select(.event=="stage" and .status=="error") | {unit, stage, check, summary}' results/record.jsonl

# tokens per task, from the agent stage (a real blueprint)
jq -s 'map(select(.event=="stage" and .stage=="agent")) | group_by(.unit)
  | map({task: .[0].unit, tokens_in: (map(.usage.tokens_in? // 0) | add)})' results/record.jsonl
```

What a stage wrote in full (its `details`, for example which hidden checks failed) is in `results/tasks/<task>/<stage>/.../result/result.json`, next to its `log.txt`.

## 5. Read it honestly

- **One run is one sample.** Run each arm a few times before you say one is better ([compare two setups](compare-setups.md#run-each-arm-more-than-once)).
- **A stall is a result.** Say which task, after how many tries, and what the last feedback was.
- **An infrastructure error is not a task failure.** Fix the machine, resume, and say it happened.
- **"done" is not "good".** It means the runner reached the end. The report and the code tell you about the work.
- **Numbers are self-reported.** Tokens and cost come from the stage. Cost appears only when the arm gives the prices.

## Next

- [What a run records](../reference/observability.md): every file and every check code.
- [Compare two setups](compare-setups.md).
