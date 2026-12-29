# Guide: Running Experiments

Recipes for the things you do after the [quick start](quickstart.md): compare setups, resume, replicate, fork, read results. Every command is `agenttrial ...`; flags are in the [CLI reference](../reference/cli.md).

A reminder of the words: an **experiment** is one folder holding a frozen suite; an **arm** is a named setup inside it; a **run** is one replicate of an arm.

## Compare two setups (arms)

Two arms of one experiment share the same frozen suite and differ only in their **treatment folder**: a folder with a `treatment.yaml` (and any files it brings). The runner has no flag that changes a stage; everything that differs is written down in the arm.

```
arms/control/treatment.yaml            # stage settings only (model, endpoint)
arms/with-guide/treatment.yaml         # the same, plus: files: [{from: context, to: prompts/context}]
arms/with-guide/context/guide.md       # the guide the stage will find in its workspace
```

```bash
export AGENT_API_KEY="$MY_KEY"          # the stage reads this name; the value stays in your shell
uv run agenttrial build --suite my-suite --blueprint <blueprint-folder> \
  --runs-root ~/runs --experiment guide-test
uv run agenttrial run --runs-root ~/runs --experiment guide-test \
  --arm control --treatment arms/control --yes
uv run agenttrial run --runs-root ~/runs --experiment guide-test \
  --arm with-guide --treatment arms/with-guide --yes
```

`build` is done once per experiment: it checks the suite against its blueprint, freezes a snapshot of both and builds the images of every stage. Each arm is then made by its first `run`: its folder is checked, and copied into the experiment and frozen when you confirm the plan. If the run cannot start (a missing key, a bad fork source), no arm is made, so you can fix it and give a different folder. Later runs of an arm need no `--treatment`. An arm cannot add a stage or change the order: every stage is in the blueprint's flow, and an arm turns stages off and changes their settings and files. Its `name` in `treatment.yaml` must equal the arm name. Change **one** thing between arms, and keep a control arm with nothing extra. A suite may also ship arms of its own in `treatments/<arm>/` (the starter example ships `stub`); then no `--treatment` is needed. What a treatment can change is in the [treatment schema](../../schemas/README.md); which settings a stage reads is in its blueprint's README.

## Replicate (more runs of one arm)

One run is one sample. To see the spread, run the same arm again with a new run id; runs are listed separately and never averaged.

```bash
# the arm is already frozen; a replicate needs only a new run id
uv run agenttrial run --runs-root ~/runs --experiment guide-test --arm control --run-id run-02 --yes
```

## Resume

Run the same command again. A finished task is never repeated.

| It stopped with | Meaning | What to do |
| --- | --- | --- |
| exit 6 | a task stalled (no pass in `max_rounds`, or a stage error in the loop) | run the same command again; the task restarts from its start, and the old attempt's results are kept under `results/stalled/` |
| exit 7 | infrastructure: a stage crashed or timed out, or Docker, git or an image is missing | fix the machine, run the same command again |
| exit 5 | a conflict: another process holds the run, the suite or blueprint changed (at `build`), an arm's folder changed, or the `--tasks` range is already finished | read the message; use a new `--arm` for a changed treatment |
| exit 0 with `--tasks` | you asked for part of the tasks | give the next range, or drop `--tasks` |

Raise the round limit when resuming with `--max-rounds`; it is operational and may differ between invocations. The treatment may not change, and `run` never rebuilds.

## Fork

Start a new run from another run's code after a chosen task, to test a change from the same starting point:

```bash
uv run agenttrial run --runs-root ~/runs --experiment guide-test \
  --arm variant --treatment arms/variant --run-id run-02 \
  --fork-from control:run-01@task_05 --yes
```

The syntax is `[<experiment>/]<arm>[:<run_id>][@<task_id>]`; it needs a new `--run-id`.

## Run a part of the tasks

`--tasks task_01..task_03` runs those tasks. Use it for a cheap first look, then run the same command with the next range.

## Read the results

```bash
uv run agenttrial status --runs-root ~/runs --experiment guide-test
uv run agenttrial report --runs-root ~/runs --experiment guide-test
```

`REPORT.md` per run lists, for every task: rounds, how the stage that ends the loop finished, tokens and cost (when the stages reported them). Details a stage wrote (for example which earlier checks now fail) are in its `result.json` under `results/`. The code the run produced is in `code/<arm>/<run>/`. Read the numbers honestly: one run per arm is a single sample, a stall or a null result is a result, and usage is self-reported by the stage. See [observability](../reference/observability.md) for every file.

## Cost control

- Run the free stub first.
- Use `--tasks` for a first look.
- Check the stage's own budget (the Python agent stage stops spending at `MAX_TASK_TOKENS`, 20 million per task by default) and `--max-rounds`.
- Keep keys in your shell: a stage's `pass_env` names the variable it takes from the host; the value is never written to a file or a command line.
