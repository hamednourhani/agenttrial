# Run-Time Commands: what to use when

Read at steps 1 to 5. This is a decision cookbook. Exact flags, defaults, `--json` shapes, and exit codes are in [docs/reference/cli.md](../../../../docs/reference/cli.md); `agenttrial run --help` is always the final word. Every run command takes `--runs-root <dir>` and `--experiment <id>`; use the same root for every command of an experiment. The first command of an experiment also gets `--suite <suite>`.

Output rules: results and `--json` go to stdout; progress, warnings, and errors go to stderr. Before a run the runner prints the plan (who may read and write what) and asks for confirmation; `--yes` accepts it.

## 1. Read-only commands (no cost, no risk)

| Command | Use it to |
| --- | --- |
| `agenttrial --version` | See which version runs (step 1) |
| `agenttrial validate <suite>` | Check a suite before spending money (step 1) |
| `agenttrial inspect <suite>` | Show the plan: access matrix, networks, warnings (step 1) |
| `agenttrial status --runs-root <dir> --experiment <id>` | State per run: `created`, `running`, `partial`, `interrupted`, `stalled`, `finished` |
| `agenttrial report --runs-root <dir> --experiment <id>` | Write `REPORT.md` for every run; safe to repeat |

## 2. Create the first arm (freezes the suite)

Passing `--suite` creates the experiment: the suite is compiled first (a bad suite creates nothing), image tags are resolved to ids, and the suite is frozen. It exits `5` if the experiment already holds a different suite.

```bash
agenttrial run --runs-root <runs-root> --experiment <id> --suite <suite> --arm <control> --model <model> --base-url <base-url> --api-key-env <KEY_ENV_NAME> --yes
```

Optional flags, ask before adding: `--tasks task_01..task_03` (run a slice), `--description "<text>"`, `--price-input-uncached`, `--price-input-cached`, `--price-output` (USD per 1M tokens, same on every arm; all three are needed for a cost), `--temperature none` (models that reject it), `--reasoning-effort <level>`, `--max-rounds`, `--max-task-tokens`.

`--max-iters` is an alias of `--max-rounds`. Offline dry run with the scripted agent (no key, no cost):

```bash
agenttrial run --runs-root <scratch-dir> --experiment <proof-id> --suite <suite> --arm reference --agent stub --stub-script <script> --max-rounds 1 --yes
```

## 3. Add another arm

Omit `--suite`. Give the new arm its treatment flags. Repeat `--context` once per file or folder, in the order they should be shown.

```bash
agenttrial run --runs-root <runs-root> --experiment <id> --arm <treatment> --model <model> --base-url <base-url> --api-key-env <KEY_ENV_NAME> --context <guide-file> --yes
```

Use the same model, endpoint, prices, temperature, and limits as the control. Only the variable differs.

## 4. More runs of an arm (replicates)

A new run id of an existing arm. Repeat the arm's flags exactly (a different flag is refused, exit `2` or `5`).

```bash
agenttrial run --runs-root <runs-root> --experiment <id> --arm <arm> --run-id run-02 --model <model> --base-url <base-url> --api-key-env <KEY_ENV_NAME> --yes
```

## 5. Resume

Run the same command again. A finished task is never repeated; a stalled task restarts from its start (its old results are kept aside). Raising `--max-rounds` or `--max-task-tokens` is allowed and is a deviation to disclose. A `--tasks` range that is already finished is refused (exit `5`): give the next range or drop `--tasks`.

## 6. Fork

Start a new run from another run's code after a finished task:

```bash
agenttrial run --runs-root <runs-root> --experiment <id> --arm <new-arm> --run-id run-02 --fork-from <source-arm>:run-01@task_05 ... --yes
```

The source may be in another experiment: `--fork-from <other-exp>/<arm>:<run>@<task>`.
