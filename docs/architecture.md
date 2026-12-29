# Architecture

This page explains how `agenttrial` works: what a flow is, how the runner executes it, what a stage can see, how an experiment is created and frozen, how resume and fork behave, what the threat model covers, and how the repository is laid out. Read it top to bottom once. Terms are defined in the [glossary](GLOSSARY.md). The reasons behind each choice are in the ADRs (0001-0024) and in the design record [RFC-0004](design/0004-flow-runner-and-stage-model.md).

## 1. What it is

`agenttrial` runs a **flow** (a list of **stages**) for every **task** of a **suite**, records exactly what each stage wrote, and lets you compare setups (**arms**) of the same flow. The flow is data: YAML files. The runner does not know what a stage does. "Agent", "gate", "smoke check", "judge" and "report" are just stages.

A suite holds only the content of an experiment (tasks, hidden checks, brief) and **names a blueprint**; the blueprint holds how it runs (flow, stages, environments, the programs and images). The tool ships one dummy blueprint, [starter](../blueprints/starter/README.md); the ready-made ones (for example an agent that builds a program task by task while hidden scenarios are re-run after every task) are in the `agenttrial-blueprints` repository.

It is not a coding agent, not a hosted service, and not a repository of benchmark suites (suites live in their own repositories).

## 2. The files: kinds

Every file is a **kind** with a version and the same envelope (`kind`, `version`, `name`, `spec`). Schemas are in [schemas/](../schemas/README.md).

| Kind | What it is |
| --- | --- |
| `Suite` | The tasks, the data (files) the stages may use, and the name of its blueprint. Treatment-neutral. It holds nothing about how it runs. |
| `Blueprint` | How a kind of experiment runs: the default flow, where the task text is placed, and which workspace names a suite must supply (`needs`). Its folder also holds the flow, stage and environment files, the programs and the images. |
| `Flow` | The order of the stages, per task and once per run, and which folders each stage may read and write. A `loop` repeats its stages (and the loops inside it) until all of them pass. |
| `Stage` | One step: the command to run, its environment variables, its timeout. |
| `Environment` | Where a stage runs: `host` (no isolation: nothing is enforced, it only warns and proposes a container), `container` (Docker), `stub` (tests). |
| `Treatment` | What one arm changes: stage settings, which stages are off, extra files. Never the stages themselves or their order. |
| `FlowState`, `Provenance` | What the runner writes about a run and an experiment. |

## 3. The runner

```mermaid
flowchart LR
    C["compile<br/>(suite + arm)"] --> P["plan shown,<br/>confirmed"]
    P --> F["freeze<br/>(hash)"]
    F --> T["for each task:<br/>run the stages"]
    T --> R["record<br/>verbatim"]
```

- **Phase 1, blind.** The runner runs the stages in order and records each result. It knows folders, statuses and numbers; it does not know what is right.
- **Phase 2, loops.** A `loop` runs its stages in order. A stage whose status is not `pass` sends the loop back to its start (try 2, 3, ...) and the stages after it do not run in that try. A loop may hold other loops: a fail inside the inner loop repeats only the inner loop, and an inner loop that runs out of `max_tries` counts as a failed try of the loop around it. Running out of tries in the outermost loop is a **stall**: the run stops, keeps everything, and resumes with the same command. Stages before or after the loop run once. Worked examples with diagrams: [Loops](concepts/loops.md).
- **Brakes.** A task has a time limit and a loop has a try limit; the runner reads no result for either. A brake stops a task and notes why; it is not a fail. A stage that spends keeps its own budget.
- **Retries.** A stage can be retried for the outcomes the flow names (for example a timeout), from a clean copy of its folders.

The runner talks to a stage only through the `Environment` contract: a command, the folders to expose, environment variables, a timeout, limits. A stage writes `result.json` (`status`, `summary`, optional `details` and `usage`) and the runner stores it per attempt.

**The runner is blind** ([ADR-0023](adr/0023-the-runner-is-blind-to-stages.md)). It runs the stages a flow lists, in order, and loops where the flow says so; it does not know which stage writes code, which judges, or whether a model exists. There is no command-line flag that changes a stage. What a stage is lives in its own file; what differs between arms is a treatment folder; a secret is a host variable a stage names in its `run.pass_env`. The `run` block is opaque to the runner; only the stage's environment reads it. A test fails if the runner's source names a stage purpose.

## 4. What a stage can see

There is **one shared workspace** per run. The flow lists, per stage, the folders it may `read` and `write`, and which earlier stages' `results` it receives. The environment enforces the list (a container mounts only those folders; the network is the stage's own `run` setting, off by default). The runner shows this as an access matrix before the run and asks you to confirm it (`--yes` skips the question).

This is how hidden scenarios stay hidden: the stage that writes the code does not list the checks folder, so it is not mounted. **The host environment enforces nothing.** A stage on it can read and write anything this user can, whatever its lists say. The flow must accept that with `unenforced`, and the plan prints a warning that proposes a container environment. Use the host only for trusted, harmless stages (for example a report that only reads), never for a stage that runs a model or generated code.

The runner snapshots the workspace in git, in a folder outside the workspace, after each attempt. Only folders that some stage may write are tracked, and suite data never enters that git.

## 5. Experiments, arms and freezing

An **experiment** is one folder under your runs root, made by `agenttrial build`. `build` reads the suite and the blueprint it names, compiles them together (a bad pair creates nothing), freezes a copy of the suite in `snapshot/` and of the whole blueprint in `snapshot/blueprint/` (with file hashes in `provenance.yaml`), creates the arm, prepares the environments (a container builds its image from the blueprint; images are not pinned by id, so a rebuild on another machine can differ slightly) and checks the machine. `run` then reads only the frozen copy, so it needs neither source folder. An **arm** is the flow plus one treatment, frozen and hashed when first built; a **run** is one replicate of an arm. Repeating `build` on the same inputs changes nothing and repeating `run` resumes; a changed suite, blueprint or arm is refused, because a frozen thing never changes. To test something else, make a new arm.

A run starts from the frozen snapshot only. A **fork** starts a new run from another run's workspace after a chosen task (`--fork-from`), in the same or another experiment.

## 6. Resume, locks and exit codes

- A run holds a lock file (with its process id) while it runs; a second run on it is refused (exit 5).
- Stalls and infrastructure errors are resumable (exit 6 and 7). A stalled task restarts from the git snapshot taken at its start, and the earlier attempt's results are kept aside.
- Runs made by the 0.x line are recognized, named, and refused (exit 5). Open them with 0.7.x.

## 7. Threat model, in short

A stage is trusted to try, not to behave (the one that runs a model most of all). It runs in a container with no extra capabilities, a read-only root file system, only the listed folders mounted, and no network unless its stage asks for it. Secrets are passed by name, never written to files, and the scrubber removes local paths from everything recorded, and one mandatory last step hides secret-looking values without knowing any variable name (best effort); a planted canary test proves the canary part. A `host` stage has none of this: it is not isolated, the plan says so, and we recommend a container.

## 8. Repository layout

```
src/agenttrial/
  flow/        the runner core: standard library only, no I/O assumptions (INV-02, INV-03)
  flowio/      YAML loader, experiments on disk, containers, locks, report, CLI
blueprints/    the starter blueprint (a dummy: host environment, stdlib programs); real ones are in the agenttrial-blueprints repository
schemas/       # 9 YAML schemas, frozen by a hash snapshot, with examples
examples/      the starter suite, which runs for free
docs/          start, how-to, reference, concepts, ADRs, design record
tests/         flow/, flowio/, architecture/ (governance), docs/, schemas/, repo/
.claude/       skills for users (suite-design, blueprint-design, run-experiment) and contributors (gatekeep)
```

Dependency direction: `flow/` imports only the standard library; `flowio/` imports `flow/` (and PyYAML in one file); blueprint programs import nothing from `agenttrial`, because they run inside images (or, for the starter, on the host) that have only their own libraries.
