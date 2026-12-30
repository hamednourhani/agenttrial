# Playbook: Using `agenttrial` (For Operators & Their AI Assistants)

How to run, resume, fork, monitor and troubleshoot experiments. It is for operators and for AI assistants helping them. Every flag, with examples, is in the [command reference](../reference/cli.md); step-by-step pages are in the [how-to guides](../README.md#how-to-guides).

## 1. Command map

- `agenttrial validate <suite> --blueprint <folder>` - check a suite against its blueprint before spending money (exit 3 lists every problem).
- `agenttrial inspect <suite> --blueprint <folder>` - print the plan: who may read and write which folder, networks, warnings.
- `agenttrial build ...` - get an experiment ready: once per experiment: check, freeze a snapshot of the suite and the blueprint, build the images of every stage, check the machine. Always before `run`.
- `agenttrial run ...` - run an arm of a built experiment (its first run freezes the arm's treatment folder), or resume. It has no flag that changes a stage.
- `agenttrial status ...` - one line per run: `created`, `running`, `partial`, `interrupted`, `stalled`, `finished`.
- `agenttrial report ...` - write `REPORT.md` for every run.

Results and `--json` go to standard output; progress and warnings go to standard error. Needs Docker for container blueprints; `agenttrial build` builds their images. A missing image stops `build` or `run` before anything starts and the message says how to get it.

## 2. Choose: create, add an arm, resume, or fork

1. **New experiment:** `agenttrial build --suite <path> --blueprint <blueprint-root> --runs-root <dir> --experiment <id>`, once. It compiles the suite with its blueprint first (a bad one creates nothing), freezes both, builds the images and prints the next command.
2. **First run of an arm:** `agenttrial run --runs-root <dir> --experiment <id> --arm <name> --treatment <folder>` (a folder with a `treatment.yaml` whose `name` is the arm; omit it for an arm the suite ships). No new `build`. The arm is frozen when the plan is confirmed; if the run cannot start, no arm is made.
3. **Resume or replicate:** repeat the same `run` command (a replicate adds `--run-id`). The try limit (`--max-tries`) may change. A changed suite or blueprint is refused by `build` (exit 5); a different folder for a frozen arm is refused by `run` (exit 5): use a new arm.
4. **Fork:** `run --arm <new> --treatment <folder> --run-id <new> --fork-from [<experiment>/]<arm>[:<run>][@<task>]`.

## 3. Read the exit code

| Exit | Meaning | Action |
| --- | --- | --- |
| `0` | Done (the runner finished; not a verdict on the work) | `agenttrial report` |
| `1` | Unexpected error | read the message; report a bug |
| `2` | Bad usage (a reversed `--tasks` range, a flag that cannot combine) | fix the flags |
| `3` | Invalid suite, blueprint or arm | `agenttrial validate <suite> --blueprint <folder>` and fix every listed problem |
| `4` | Not found, or `run` before `build` | check `--runs-root` and `--experiment`; run `agenttrial build` |
| `5` | Conflict: exists, locked, suite or arm changed, finished range, or a run from the 0.x line | read the message; new arm for a changed treatment |
| `6` | A task stalled (no pass in `max_tries`). A stage error is exit `7`, not `6` | read the last result; resume, maybe with a higher `--max-tries` (and say so) |
| `7` | Infrastructure (a stage crashed or timed out, or Docker, git or an image is missing) | fix the machine, resume |

## 4. Safety and cost rules

- **Before a real run:** show the plan, the task count and the stage's own token budget; offer the free stub arm first (an arm folder whose treatment makes the code stage replay a script; the example suite ships one).
- **Never edit** `snapshot/`, `arms/` or anything under `runs/` by hand.
- **Hidden checks stay hidden only in a container.** The `container` environment mounts only the folders a stage lists. The `host` environment enforces nothing: a stage on it can read and write anything this user can, whatever its lists say. If a plan shows a stage on the host (`UNENFORCED`), say so plainly and propose a container environment; never run a stage that executes a model or generated code on the host.
- **Never pass a secret value:** keys are host variables that a stage file lists under `pass_env`; export them in the shell, never on a command line or in a file.
- **Never re-run finished tasks by hand;** resume skips them.
- **Watch progress** on standard error, or with `agenttrial status`.
- Pricing: the stage reports its own cost when its treatment gives the prices; otherwise the report has no `cost` column (a task that reported none shows `-`).
