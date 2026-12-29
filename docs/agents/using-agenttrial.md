# Playbook: Using `agenttrial` (For Operators & Their AI Assistants)

How to run, resume, fork, monitor and troubleshoot experiments. It is for operators and for AI assistants helping them. Authoritative for this topic; the full flag list is in the [CLI reference](../reference/cli.md).

## 1. Command map

- `agenttrial validate <suite>` - check a suite before spending money (exit 3 lists every problem).
- `agenttrial inspect <suite>` - print the plan: who may read and write which folder, networks, warnings.
- `agenttrial run ...` - create the experiment (`--suite`), create the arm (a treatment folder), run, or resume. It has no flag that changes a stage.
- `agenttrial status ...` - one line per run: `created`, `running`, `partial`, `interrupted`, `stalled`, `finished`.
- `agenttrial report ...` - write `REPORT.md` for every run.

Results and `--json` go to standard output; progress and warnings go to standard error. Needs Docker and the stage images of the blueprint the suite uses (for ours, `docker/build.sh` in a clone) for container suites; a missing image stops the run before it starts and the message says how to get it.

## 2. Choose: create, add an arm, resume, or fork

1. **New experiment:** `--suite <path> --arm <name> --runs-root <dir> --experiment <id>`. The suite is compiled first; a bad suite creates nothing. It is then frozen.
2. **Another arm:** omit `--suite`; give `--arm <new> --treatment <folder>` (a folder with a `treatment.yaml` whose `name` is the arm).
3. **Resume:** repeat the same command. The same `--treatment` folder is fine; a changed one is refused (use a new arm). The round limit (`--max-rounds`) may change.
4. **Fork:** `--arm <new> --run-id <new> --fork-from [<experiment>/]<arm>[:<run>][@<task>]`.

## 3. Read the exit code

| Exit | Meaning | Action |
| --- | --- | --- |
| `0` | Done (the runner finished; not a verdict on the work) | `agenttrial report` |
| `1` | Unexpected error | read the message; report a bug |
| `2` | Bad usage (a reversed `--tasks` range, a flag that cannot combine) | fix the flags |
| `3` | Invalid suite | `agenttrial validate <suite>` and fix every listed problem |
| `4` | Not found | check `--runs-root` and `--experiment` |
| `5` | Conflict: exists, locked, suite or arm changed, finished range, or a run from the 0.x line | read the message; new arm for a changed treatment |
| `6` | A task stalled (no pass in `max_rounds`, or a stage error in the loop) | read the last result; resume, maybe with a higher `--max-rounds` (and say so) |
| `7` | Infrastructure (a stage crashed or timed out, or Docker, git or an image is missing) | fix the machine, resume |

## 4. Safety and cost rules

- **Before a real run:** show the plan, the task count and the stage's own token budget; offer the free stub arm first (an arm folder whose treatment makes the code stage replay a script; the example suite ships one).
- **Never edit** `snapshot/`, `arms/` or anything under `runs/` by hand.
- **Hidden checks stay hidden only in a container.** The `container` environment mounts only the folders a stage lists. The `host` environment enforces nothing: a stage on it can read and write anything this user can, whatever its lists say. If a plan shows a stage on the host (`UNENFORCED`), say so plainly and propose a container environment; never run a stage that executes a model or generated code on the host.
- **Never pass a secret value:** keys are host variables that a stage file lists under `pass_env`; export them in the shell, never on a command line or in a file.
- **Never re-run finished tasks by hand;** resume skips them.
- **Watch progress** on standard error, or with `agenttrial status`.
- Pricing: the stage reports its own cost when its treatment gives the prices; otherwise the report says `n/a`.
