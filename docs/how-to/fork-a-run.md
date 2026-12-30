# How to fork a run

A **fork** starts a new run from the code another run had after a chosen task. Use it to test a change from the same starting point, without paying again for the tasks before it.

```
run control:run-01   task_01 -> task_02 -> task_03 -> task_04 -> ...
                                           |
                                           | fork after task_03
                                           v
run variant:run-01                         task_04 -> task_05 -> ...
```

## Example: try a guide from task 4 on

You ran the arm `control` (see [run an experiment](run-an-experiment.md)). Now you want to know if a guide helps once the program is bigger. Make a new arm folder `arms/variant` (as in [compare two setups](compare-setups.md)) and fork:

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment py-01 \
  --arm variant \
  --treatment arms/variant \
  --fork-from control:run-01@task_03 \
  --yes
```

The new run starts with the code of `control:run-01` as it was after `task_03`, and runs `task_04` and the tasks after it with the `variant` arm.

## The `--fork-from` value

```
[<experiment>/]<arm>[:<run_id>][@<task_id>]
```

| Part | Meaning | When left out |
| --- | --- | --- |
| `<experiment>/` | take the code from another experiment | this experiment |
| `<arm>` | the arm of the run to fork | (required) |
| `:<run_id>` | which run of that arm | `run-01` |
| `@<task_id>` | the last task whose code you take | the last task that run finished |

Examples:

| Value | Takes the code of |
| --- | --- |
| `control` | `control:run-01` after its last finished task |
| `control:run-02@task_05` | run 2 of `control`, after `task_05` |
| `py-00/control@task_05` | arm `control` of the experiment `py-00`, after `task_05` |

## Rules

- The new run needs a run id that does not exist yet in its arm. For a new arm, the default `run-01` is fine; to fork into an arm that already has `run-01`, give `--run-id run-02`.
- Forking from another experiment works only if it was built from the same suite and blueprint.
- The fork copies code, not results. The new run's report has a row only for the tasks it ran itself; its "Tasks finished" count also includes the tasks it took over.

## Try it for free

On the free starter experiment from the [quick start](../start/quickstart.md):

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment try-01 \
  --arm stub \
  --run-id run-02 \
  --fork-from stub:run-01@task_01 \
  --yes
```

It runs only `task_02`, starting from the answers `stub:run-01` had after `task_01`.

## Next

- [Read the results](read-the-results.md).
- [Command reference: run](../reference/cli.md#run).
