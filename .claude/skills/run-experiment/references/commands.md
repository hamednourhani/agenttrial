# Run-Time Commands: what to use when

Read at steps 1 to 5. This is a decision cookbook for the commands the runner provides at run time. Exact flags, defaults, `--json` shapes, and exit codes are in [docs/reference/cli.md](../../../../docs/reference/cli.md); `agenttrial run --help` is always the final word. Every command below takes `--runs-root <dir>` (or the `AGENTTRIAL_RUNS_ROOT` environment variable). Use the same root for every command of an experiment.

Output rules: results and `--json` go to stdout; progress, warnings, and errors go to stderr. A `--json` failure prints `{"ok": false, "exit_code": N, "error": {...}}`.

## 1. Read-only commands (no cost, no risk)

| Command | Use it to |
| --- | --- |
| `agenttrial adapters --json` | See which agents, gates, and metrics exist (step 1) |
| `agenttrial validate <suite> --json` | Check a suite before spending money (step 1) |
| `agenttrial inspect <suite> --json` | Show task order and required adapters (step 1) |
| `agenttrial schemas show run-log` | Read the exact event shape when analysing |
| `agenttrial status <experiment-id> --json` | State per path and run, tasks passed and pending, tokens, cost so far, `next_action`  |
| `agenttrial report <experiment-id>` | Summary plus writes `REPORT.md` ; safe to repeat, same bytes |
| `agenttrial report <experiment-id> --json` | The same data for analysis  |
| `agenttrial guide using` | Packaged operator playbook (when no checkout) |
| `agenttrial guide analysis` | Packaged reading rules and `jq` queries  |

## 2. Create the first path (freezes the suite snapshot)

Passing `--suite` creates the experiment and snapshots the suite once. It exits `5` if the experiment id already exists.

```bash
agenttrial run --suite <suite> --experiment-id <experiment-id> --arm <control> --agent direct_api --base-url <base-url> --api-key-env <KEY_ENV_NAME> --model <model> --runs-root <runs-root>
```

Optional flags, ask before adding: `--arm-description "<text>"` (short human description frozen in `treatment.json` and shown in reports), `--tasks task_01..task_03` (run a slice), `--require-clean` (fail if the suite git tree is dirty), `--price-input-uncached`, `--price-input-cached`, `--price-output` (USD per 1M tokens, same on every path), `--temperature none` (models that reject it), `--reasoning-effort <level>` (optional provider-neutral string sent on Chat Completions requests only when set, frozen per arm), `--metrics`, and the operational limits `--max-iters`, `--max-task-tokens`, `--max-response-tokens`, `--auto-smoke-retries`, `--step-cap`, `--request-timeout`, `--provider-retries`.

Offline dry run with the scripted agent (no key, no cost):

```bash
agenttrial run --suite <suite> --experiment-id <proof-id> --arm reference --agent stub --stub-script <script> --runs-root <scratch-dir>
```

## 3. Add another path (extend mode)

Omit `--suite`. Treatment flags are required for a new path. Repeat `--context` once per file or folder, in the order they should enter the prompt.

```bash
agenttrial run --experiment-id <experiment-id> --arm <treatment> --agent direct_api --base-url <base-url> --api-key-env <KEY_ENV_NAME> --model <model> --context <guide-file> --runs-root <runs-root>
```

Use the same model, endpoint, prices, temperature, and limits as the control. Only the variable differs.

## 4. Replicates (repeat runs of an existing path)

**Limits are not remembered.** Every command (create, extend, replicate, resume) uses the default limits unless you pass the limit flags again. Repeat the plan's limits (for example `--max-iters 1`) on every command; a replicate that silently runs with defaults is not comparable and, with retries, may see the expected answers in gate feedback.

A replicate is a new run id of an existing path. **Omit all treatment flags**; the frozen treatment is reused.

```bash
agenttrial run --experiment-id <experiment-id> --arm <arm> --run-id run-02 --max-iters 1 --runs-root <runs-root>
```

## 5. Resume, continue, and change limits

Resume a stalled, errored, or interrupted run, or run the tasks not yet done. **Omit all treatment flags**; passing one exits `2` (`E_TREATMENT_FROZEN`). Optional flags accepted on resume are the operational limits (`--max-iters`, `--max-task-tokens`, `--max-response-tokens`, `--auto-smoke-retries`, `--step-cap`, `--request-timeout`, `--provider-retries`), `--tasks`, and `--api-key-env`. Any change vs. the previous task is recorded in one `limits_changed` note.

```bash
agenttrial run --experiment-id <experiment-id> --arm <arm> --runs-root <runs-root>
```

Raise a limit (a recorded `limits_changed` deviation; ask the user first):

```bash
agenttrial run --experiment-id <experiment-id> --arm <arm> --max-task-tokens 32000000 --max-response-tokens 16384 --request-timeout 240 --provider-retries 5 --runs-root <runs-root>
```

Passed tasks are skipped. A stopped task restarts from its clean base commit as the next attempt; earlier attempts keep their cost in the totals.

## 6. Fork (continue from another path's code)

```bash
agenttrial run --experiment-id <experiment-id> --arm <new-arm> --fork-from <source-arm>:run-01@task_10 --agent direct_api --base-url <base-url> --api-key-env <KEY_ENV_NAME> --model <model> --runs-root <runs-root>
```

Or fork across experiments into a new experiment folder (omitting `--suite` clones the verified source snapshot automatically; restore the source git bundle into `.workspaces/` first if missing):

```bash
agenttrial run --experiment-id <new-experiment-id> --arm <new-arm> --fork-from <source-experiment-id>/<source-arm>:run-01@task_10 --agent direct_api --base-url <base-url> --api-key-env <KEY_ENV_NAME> --model <model> --runs-root <runs-root>
```

The source run must not be running. The new path inherits tasks up to the named one without their cost. It answers a different question than a from-scratch path; say so in the write-up.

## 7. Observability flags

| Flag | Effect | Ask first? |
| --- | --- | --- |
| `-v` or `--verbose` | Debug detail on stderr | No |
| `-q` or `--quiet` | Warnings and errors only | No |
| `--log-level <level>` | Explicit console level | No |
| `--log-http` | Writes redacted JSONL request and response exchanges to `.logs/<arm>/<run-id>.http.jsonl` | **Yes** |
| `--json` | Machine-readable result on stdout (`ok`, `outcome`, `tasks_passed`, `exit_code`) | No |

The operator log is `<runs-root>/<experiment-id>/.logs/<arm>/<run-id>.log` and is never read by `report`.

## 8. Choosing the mode

| Situation | Command shape |
| --- | --- |
| Brand-new experiment | create (section 2) |
| New path in the same experiment | extend (section 3) |
| Another repeat of a path | replicate (section 4) |
| Same run stopped or paused | resume (section 5) |
| Branch from another path's code | fork (section 6) |
| Run only part of the tasks | add `--tasks <first>..<last>` to any of the above |
