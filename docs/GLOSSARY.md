# Glossary

This page defines the terms used in the code, schemas, CLI and docs. Check it whenever a word in another page is unclear. Each concept has exactly one word.

| Term | Exact definition |
| --- | --- |
| **Suite** | A folder (kind `Suite`) with the ordered tasks, the data stages may use (briefs, hidden checks) and the name of its blueprint. It says nothing about how it runs, and it has no model, agent or guide in it: those are treatments. |
| **Task** | One ordered requirement of a suite (`task_01`, `task_02`, ...). Tasks run in order on the same workspace, so each builds on the last. |
| **Flow** | The order of the stages for each task (and before or after all tasks), with the folders each stage may read and write. Written in the blueprint's `flows/<name>.yaml`. |
| **Stage** | One step of a flow: a command with its environment variables and timeout. The runner knows no stage by name: "agent", "smoke", "gate", "metrics" and "judge" are names a blueprint chose, not roles of the tool. |
| **Environment** | Where a stage runs: `host` or `container` (`stub` in tests). The container enforces the folder lists. The host does not: it only warns, and the plan proposes a container. |
| **Blueprint** | The machinery of one kind of experiment, in a folder with a `blueprint.yaml`: the default flow, the stage files, the environment files, the programs the stages run and the Dockerfiles of their images. It declares what a suite must supply (`needs`). A suite names it; `build` takes its root folder. The tool ships a dummy (`starter`); real ones are in the `agenttrial-blueprints` repository. |
| **Build** | The step before `run`: check the suite against its blueprint, freeze a snapshot of both, create the arm, prepare the environments (a container builds its image) and check the machine. `run` only runs what was built. |
| **Loop** | A group of stages (and other loops) repeated in tries until all of them pass or `max_tries` is reached. A stage that does not pass sends its own loop back to its start. A loop that runs out of tries fails the loop around it, or stalls the task when it is the outermost ([guide](guides/loops.md)). |
| **Deciding stage** | The one stage in a loop whose status (`pass`) ends the loop. The runner reads nothing else about results. |
| **Try** | One go at a task: the loop's stages run once, in order. A task gets up to `max_tries` tries, the first included; every try after the first is a **retry**. A try never means re-running one stage (that is an attempt). |
| **Attempt** | One execution of a stage, numbered from 1. A re-run after a crash or timeout (the stage file's `retry`), or a resume, makes a new attempt; each is kept. |
| **Stall** | A loop used all its tries without a pass, or a stage error stopped it. The run keeps everything and resumes with the same command (exit 6). |
| **Infrastructure error** | A stage that crashed, timed out, wrote no valid result, or a machine problem (Docker, git, image). Never counted as a task failure (exit 7). |
| **Brake** | A limit on a task (tokens, time) that stops it and notes why. Not a fail. |
| **Treatment** | What one arm changes about the flow, written in a folder (`treatment.yaml` plus its files): stage settings, which stages are off, extra files (a guide). It never adds a stage. Given with `--treatment` or shipped in the suite's `treatments/<arm>/`; frozen with the arm. There is no command-line flag for any of it. |
| **Arm** | A named setup inside an experiment: the flow plus one treatment, frozen and hashed when created. |
| **Run** | One replicate of an arm (`run-01`, `run-02`, ...). Reports list runs separately, with no averaging. |
| **Experiment** | One folder under the runs root: a frozen suite snapshot plus its arms and runs. |
| **Snapshot** | The frozen copy of the suite (`snapshot/`), and also the runner's git copies of the workspace after each attempt (`runs/.../git`). |
| **Workspace** | The one shared folder tree a run's stages work in. Stages see only the folders the flow lists for them. |
| **Result** | What a stage wrote to `result.json`: `status`, `summary`, optional `details` and self-reported `usage`. Recorded verbatim after scrubbing. |
| **Finding** | A scrubbing note: that a secret or path was found, and in which kind of place. It never holds the value. |
| **Scenario** | One hidden black-box check of the Python blueprint's gate (`{task_id}:{name}`), run against a fresh instance of the agent's program. |
| **Active set** | The scenarios of all tasks up to the current one, minus any a later task `supersedes`. The blueprint's gate runs the whole active set every try. |
| **Regression** | A scenario of an earlier task that fails after a later task. |
| **Fork** | A new run that starts from another run's workspace after a chosen task (`--fork-from`). |
| **Provenance** | `provenance.yaml`: the file hashes of the snapshot and the tool version of an experiment, written last. |

This file is the source of truth for terminology; keep code identifiers aligned with these terms.
