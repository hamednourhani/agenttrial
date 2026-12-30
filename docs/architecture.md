# Architecture

The high-level design of `agenttrial`: what the parts are, who owns what, and how they connect. It does not repeat the how-to pages. For commands see the [reference](reference/cli.md); for the words see the [glossary](GLOSSARY.md); for why each choice was made see the [ADRs](adr/README.md) (0001-0024) and the design record [RFC-0004](design/0004-flow-runner-and-stage-model.md).

## 1. The idea in one picture

`agenttrial` is a small, blind **runner** that executes a **flow** (stages in order, with loops) for every task of a suite, and records exactly what happened. Everything that gives the experiment its meaning (what a stage does, which language, which model, what counts as a pass) lives **outside** the runner, in files and programs you can swap.

```mermaid
flowchart TB
    subgraph you["What you write"]
        SU["Suite<br/>tasks, hidden checks, brief"]
        AR["Arm (treatment)<br/>what differs in one setup"]
    end
    subgraph bp["Blueprint: how this kind of experiment runs"]
        FL["Flow<br/>stages in order, loops, who may see what"]
        ST["Stage files<br/>command, environment, time limit"]
        EN["Environment files<br/>host or container, image"]
        PR["Programs and images<br/>the code a stage runs"]
    end
    subgraph tool["agenttrial: the tool"]
        CO["Compiler<br/>checks that the pieces fit"]
        RU["Runner<br/>runs the flow, records, resumes"]
        EC["Environment components<br/>host, container"]
    end
    SU --> CO
    AR --> CO
    FL --> CO
    ST --> CO
    EN --> CO
    CO --> RU
    RU --> EC
    EC --> PR
```

Three rules shape the whole design:

1. **The flow is data.** A flow is a YAML file listing stage names. Adding a judge, a linter or a report is a new stage file, not a code change.
2. **The runner is blind.** It reads a short, reviewed list of names (a stage's `status`, its time limit, a loop's tries) and nothing else. It does not know which stage writes code, which one judges, or whether a model exists. A test fails if its source names a stage purpose ([ADR-0023](adr/0023-the-runner-is-blind-to-stages.md)).
3. **Frozen before it runs.** The suite, the blueprint and each arm are copied and hashed before the first stage starts. A run reads only the frozen copy, so what ran can always be explained.

## 2. Separation of concerns

Each question has exactly one owner. This is what keeps the runner small and the rest flexible.

| Question | Owner | The runner knows it? |
| --- | --- | --- |
| What are the tasks, and what are the hidden checks? | the **suite** | no: it only places the suite's files in the workspace |
| Which stages run, in what order, with which loops? | the **flow** (in a blueprint) | yes, as names and order only |
| Who may read or write which folder? | the **flow**, enforced by the **environment** | yes, as lists of paths |
| What does a stage do? In which language? | the stage's **program** | no |
| Where does a stage run (this machine, a container, which image)? | the **environment** file and component | by name only |
| Which model, endpoint, prices, extra files for this setup? | the **arm** (treatment) | no: it merges the arm over the stage's `run` block without opening it |
| What is a pass? | the stage, by writing `status` | yes: `pass`, `fail`, `error`, `skipped` |
| How many tries, how long may a task take? | the flow (`max_tries`, `task_timeout_seconds`) | yes: it counts and watches a clock |
| How much may a model spend? | the stage that spends (its own budget) | no |
| What happened? | the **record** the runner writes | writes it, never judges it |

The result: a new language, a new kind of check, a new model provider or an experiment with no model at all needs **no change to the runner**.

## 3. The kinds and how they connect

Every file is a *kind* with the same envelope (`kind`, `version`, `name`, `spec`). Field by field: [files reference](reference/files.md).

```mermaid
flowchart LR
    Suite -->|"names"| Blueprint
    Blueprint -->|"default"| Flow
    Flow -->|"lists"| Stage
    Stage -->|"runs in"| Environment
    Treatment["Treatment (an arm)"] -.->|"turns off, or merges into run block"| Stage
    Stage -->|"writes"| Result["stage-result"]
    Runner -->|"writes"| State["FlowState, record, Provenance"]
```

| Kind | Lives in | Role |
| --- | --- | --- |
| `Suite` | the suite folder | content; names one blueprint |
| `Blueprint` | the blueprint folder | the default flow, the task file, and what a suite must supply (`needs`) |
| `Flow` | the blueprint | the order of stages in three phases (`setup`, `task`, `finish`), loops, and per stage the folders it may `read` and `write` |
| `Stage` | the blueprint | one step: environment, command, timeout, retry |
| `Environment` | the blueprint | where a stage runs |
| `Treatment` | an arm folder | what differs in one setup; it never adds a stage |
| `stage-result`, `FlowState`, `Provenance` | written during a run | what a stage said; where the run is; what was frozen |

## 4. How a suite and a blueprint fit

A suite and a blueprint are written by different people at different times. They meet in one place: the **workspace**, a shared folder tree for a run, with folder names both sides agree on.

```mermaid
flowchart LR
    subgraph suite["Suite"]
        S1["files: from prompts to prompts"]
        S2["files: from files/checks to checks"]
        S3["tasks: task_01, task_02"]
    end
    subgraph bpn["Blueprint"]
        N["needs: prompts, checks"]
        F1["agent reads: task.md, prompts, feedback<br/>agent writes: code"]
        F2["gate reads: code, checks<br/>gate writes: feedback/gate"]
    end
    subgraph ws["Workspace of one run"]
        W["task.md  prompts/  checks/  code/  feedback/"]
    end
    S1 --> W
    S2 --> W
    S3 -->|"current task text"| W
    N -.->|"must be supplied"| S1
    W --> F1
    W --> F2
```

- The blueprint **declares** what it needs (`needs`). The suite **supplies** those names (`files`).
- The compiler checks the pair before anything is created: every needed name supplied, every path a stage reads provided by suite data or by an earlier stage, no stage writing into suite data, no stage listed twice. A bad pair is exit 3 with every problem listed ([check codes](reference/observability.md#5-check-codes)).
- The runner puts only the **current** task's text in the workspace, so a stage never sees a later task.
- A suite never holds a flow, a stage or an environment. Changing how an experiment runs never touches its tasks and checks, and one blueprint serves any number of suites that supply what it needs.

Blueprints exist to make this easy: a blueprint is a ready-made, tested set of stages, programs and images for one kind of experiment, so a suite author writes only content. The tool itself ships one dummy blueprint; the real ones live in their own repository.

## 5. What happens, from files to results

```mermaid
sequenceDiagram
    actor U as You
    participant C as Compiler
    participant E as Experiment folder
    participant R as Runner
    participant V as Environment
    participant P as Stage program
    U->>C: validate or build (suite, blueprint)
    C->>C: check the pair, build the plan
    C->>E: freeze snapshot, prepare environments, record hashes
    U->>R: run (arm)
    R->>E: read only the frozen copy
    R->>R: apply the arm, compile, show the access plan
    U-->>R: confirm
    R->>E: freeze the arm and the flow hash
    loop every task, every stage
        R->>V: call the stage (command, folders, variables, timeout)
        V->>P: start it
        P->>V: result.json (status, summary, details, usage)
        V->>R: outcome
        R->>E: scrub, then record verbatim
    end
    R->>E: state, git snapshots, results
    U->>R: report
    R->>E: REPORT.md from the record
```

- **`build`** turns two folders into one frozen experiment. It is done once. It checks the pair, copies the suite and the whole blueprint into `snapshot/`, prepares every environment (a container builds its image) and checks the machine.
- **`run`** makes an arm the first time (the arm folder is checked and frozen when you confirm the plan), then runs it. Repeating the command resumes. It never reads the original suite or blueprint folders.
- **`report`** reads only the record, so it can run at any time, also on a stopped run.

## 6. The runner

### One task, stage by stage

```mermaid
flowchart TD
    A["next stage in the flow"] --> B{"turned off by the arm?"}
    B -->|"yes"| S["record skipped, counts as passed"]
    B -->|"no"| C["check inputs, call the environment"]
    C --> D["read result.json: status and summary only"]
    D --> E["scrub and record verbatim"]
    E --> F{"status"}
    F -->|"pass"| G["go on"]
    F -->|"fail"| H["back to the start of this loop: next try"]
    F -->|"error"| X["stall the task now"]
    S --> G
    G --> I{"more stages?"}
    I -->|"yes"| A
    I -->|"no"| J["save the task: git snapshot of the folders stages may write"]
```

A **loop** repeats its stages until all of them pass; a loop can hold loops. A loop that runs out of tries fails the loop around it; the outermost one running out is a **stall**: the run stops, keeps everything, and the same command resumes it. The cases are drawn in [how loops work](concepts/loops.md).

### What the runner owns

- **Order and loops:** stages in order; `loop` groups with their own `max_tries` (10 when left out).
- **Brakes that read no result:** a try limit per loop and an active-time limit per task. A brake stops a task and says why; it is not a fail.
- **Retries:** a stage may be run again for the outcomes the flow names (`error`, `timeout`), from a clean copy of its folders. A `fail` is never retried; that is the loop's job.
- **State and snapshots:** a small `FlowState` file (separate from the logs) says where the run is. After each task the folders stages may write are committed to a git folder kept outside the workspace; a stalled task restarts from the snapshot taken at its start.
- **Recording:** one line per stage run in `record.jsonl`, the stage's own words stored verbatim after scrubbing; a mandatory last step hides secrets in the whole run folder.
- **Locks:** one writer per run.

### What the runner never does

It never opens a `run` block, never reads a result's `details` or `usage`, counts no tokens, prices nothing, names no stage, and has no flag that changes a stage. Whatever stages report under `usage` is stored as it came, and the report adds the numbers up by name.

## 7. The stage contract

Between the runner and any stage sits one narrow, language-neutral interface, so a stage can be written in any language and run anywhere an environment exists.

```mermaid
flowchart LR
    R["Runner"] -->|"StageCall: command, folders to expose,<br/>variables, timeout, limits"| V["Environment component"]
    V -->|"starts it with only those folders"| P["Stage program"]
    P -->|"writes result.json"| V
    V -->|"Outcome: exited, timed out or crashed"| R
```

| Direction | What crosses |
| --- | --- |
| runner to stage | the current task (`AGENTTRIAL_UNIT`), the try and the attempt, the workspace and result folders, the `results` of earlier stages the flow lists, and the variables of the stage's own `run` block |
| stage to runner | one `result.json`: `status`, one-line `summary`, and optional free-form `details` and `usage` |
| environment to runner | an outcome: it exited (with a code), timed out, or crashed |

An environment component implements six small operations: check a `run` block, list what it needs from the machine, prepare (build images), describe itself for the plan, say what scopes it can enforce, and run one call. Two ship with the tool: `host` and `container`. A third kind (a remote runner, say) is another component registered by type name, not a runner change.

A missing, broken or too-slow result is an **infrastructure error**, never a task fail, so a broken machine cannot look like a bad model.

## 8. Access and isolation

All stages of a run share **one workspace**. The flow lists, per stage, the folders it may `read` and `write`, and which earlier stages' results it receives. The plan prints this as a table before anything runs.

- **Hidden checks stay hidden by listing, not by trust.** The stage that writes the code does not list `checks`, so in a container it is not mounted at all.
- **The container environment enforces** read and write lists (only listed folders are mounted), a read-only root, no extra capabilities, and no network unless the stage's `run` block asks. Secrets reach a stage by **name** (`-e NAME`); no part of the tool holds or prints a value.
- **The host environment enforces nothing.** A stage there can reach anything the user can. The flow must say so (`unenforced`), and the plan warns. Use it only for trusted, harmless stages.
- **Scrubbing** replaces local paths as each stage ends, and one last mandatory step hides secret-looking values everywhere in the run folder, best effort. Planted canaries prove the check works.

The threat model in short: a stage is trusted to try, not to behave. Isolation and scrubbing limit the damage; they are not a guarantee against a determined stage on the host.

## 9. Experiments, arms and runs on disk

```mermaid
flowchart TB
    EXP["Experiment: one folder under the runs root<br/>built once from one suite and one blueprint"]
    EXP --> SNAP["snapshot/<br/>frozen suite and blueprint, never edited"]
    EXP --> ARMS["arms/<br/>one frozen treatment folder per arm"]
    EXP --> RUNS["runs/arm/run-NN/<br/>state, record, results, git snapshots, REPORT.md"]
    EXP --> WS["workspaces/ and code/<br/>the work and a clean export"]
    ARMS --> RUNS
    RUNS -.->|"fork: start from another run's code after a task"| RUNS
```

- An **arm** is the flow plus one treatment, frozen when it first runs. It can change settings in a stage's `run` block, turn a stage off, and add files and folder access; it cannot add a stage or reorder the flow. That is why two arms of one experiment differ in exactly what their folders say.
- A **run** is one replicate of an arm. A **fork** starts a new run from another run's workspace after a chosen task.
- Frozen things never change: a different suite or blueprint for an existing experiment, or a different folder for an existing arm, is refused (exit 5). To test something else, make a new arm.
- Versioned schemas guard every file kind; released schemas are frozen by a hash snapshot, and a change needs a new version and an ADR.

## 10. Where to change what

| You want to ... | You change | The runner changes? |
| --- | --- | --- |
| support another language | a blueprint: stage programs and images | no |
| add a stage (a judge, a linter, a report) | a stage file, and a line in the flow | no |
| try a different model, a guide, a setting | an arm folder | no |
| change how many tries a task gets | `max_tries` in the flow, or `--max-tries` for one run | no |
| make a different flow shape | the flow file (nest loops, drop a stage) | no |
| add a kind of environment (remote machine) | a new environment component, registered by type name | no, only the registry in the composition root |
| let the runner read one more name | `contract.py` and its test list, in a reviewed change with an ADR | yes, deliberately hard |

## 11. Code layout and dependency direction

```
src/agenttrial/
  flow/        the runner core: standard library only, no file-format or engine assumptions
  flowio/      YAML loading, experiments on disk, the container component, locks, report, the CLI
blueprints/    the starter blueprint (a dummy: host environment, stdlib programs); real ones are in agenttrial-blueprints
schemas/       # 9 YAML schemas, frozen by a hash snapshot, with examples
examples/      the starter suite, which runs for free
docs/          start, how-to, reference, concepts, ADRs, design record
tests/         flow/, flowio/, architecture/ (governance), docs/, schemas/, repo/
.claude/       skills for users (suite-design, blueprint-design, run-experiment) and contributors (gatekeep)
```

```mermaid
flowchart LR
    CLI["flowio: CLI, composition root"] --> IO["flowio: loading, experiments, report, container"]
    IO --> CORE["flow: compile, runner, loops, scrub, host"]
    PROG["Blueprint programs"] -.->|"no import, they run inside images"| CORE
```

| Module (in `flow/`) | Job |
| --- | --- |
| `compile`, `model`, `arm`, `kinds`, `paths` | check the pieces, apply an arm, produce one frozen, hashed flow |
| `runner`, `loops`, `stagerun`, `attempt` | run stages in order, loops, one attempt of one stage |
| `environment`, `host`, `process` | the environment contract and the host component |
| `recording`, `state`, `snapshot`, `scrub`, `redact` | the record, the run state, git snapshots, scrubbing |
| `plan`, `preflight`, `contract` | the access plan, machine checks, the reviewed list of names the runner reads |

The direction is enforced by tests: `flow/` never imports `flowio/` (import-linter), the runner uses only names on the reviewed list, and blueprint programs import nothing from `agenttrial`. The composition root (`flowio/cli.py` with `flowio/registry.py`) is the only place that chooses which environments exist.
