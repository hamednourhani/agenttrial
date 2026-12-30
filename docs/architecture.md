# Architecture

The high-level design of `agenttrial`: what the parts are, who owns what, and how they connect. It does not repeat the how-to pages. For commands see the [reference](reference/cli.md); for the words see the [glossary](GLOSSARY.md); for why each choice was made see the [ADRs](adr/README.md) (0001-0024) and the design record [RFC-0004](design/0004-flow-runner-and-stage-model.md).

## 1. The idea in one picture

`agenttrial` is a small **runner**. For every task of a suite it executes a **flow** (a list of steps called **stages**, with loops that repeat steps), and it records exactly what happened. The runner is **blind**: it does not know what any stage does. Everything that gives an experiment its meaning (what a stage does, which language, which model, what counts as a pass) lives **outside** the runner, in files and programs you can swap.

```mermaid
flowchart TB
    subgraph content["Content: what to solve and what to compare"]
        SU["Suite<br/>tasks, public brief, hidden checks"]
        AR["Arm<br/>one setup to test: model, guide, settings"]
    end
    subgraph bp["Blueprint: how this kind of experiment runs"]
        FL["Flow<br/>the stages, their order, the loops,<br/>and which folders each stage may see"]
        ST["Stage files<br/>what to run, where, time limit"]
        EN["Environment files<br/>this machine, or a container image"]
        PR["Programs and images<br/>the code each stage runs"]
    end
    subgraph tool["agenttrial: the tool"]
        CO["Compiler<br/>checks the pieces fit and<br/>produces one frozen flow"]
        RU["Runner<br/>runs the flow, records, resumes"]
        EC["Environment components<br/>start a stage on this machine<br/>or in a container"]
        RE["Record<br/>what every stage said, as it said it"]
    end
    SU -->|"checked together"| CO
    AR -->|"checked together"| CO
    FL -->|"checked together"| CO
    ST -->|"checked together"| CO
    EN -->|"checked together"| CO
    CO -->|"one frozen flow"| RU
    RU -->|"call one stage"| EC
    EC -->|"starts"| PR
    RU -->|"writes"| RE
```

Three rules shape the whole design:

1. **The flow is data.** A flow is a YAML file: the stages in order, the loops around them, and the folders each stage may read and write. Adding a judge, a linter or a report is a new stage file and a line in the flow, not a code change.
2. **The runner is blind.** It reads a short, reviewed list of fields (for example a result's `status`, a stage's time limit, a loop's `max_tries`) and nothing else. It does not know which stage writes code, which one judges, or whether a model exists. A test fails if its source names a stage purpose ([ADR-0023](adr/0023-the-runner-is-blind-to-stages.md)).
3. **Frozen before it runs.** The suite, the blueprint and each arm are copied and hashed before the first stage starts. A run reads only the frozen copy, so what ran can always be explained.

## 2. Separation of concerns

Each question has exactly one owner. This is what keeps the runner small and everything else flexible. The last column says whether the runner looks at the answer or only passes it along.

| Question | Owner | What the runner does with it |
| --- | --- | --- |
| What are the tasks, and what are the hidden checks? | the **suite** | nothing: it only copies the suite's files into the workspace |
| Which stages run, in what order, inside which loops? | the **flow** (part of a blueprint) | follows it: it knows stage names and their order |
| Who may read or write which folder? | the **flow** lists it, the **environment** enforces it | passes the lists to the environment |
| What does a stage do, and in which language? | the stage's **program** | nothing: it never looks inside |
| Where does a stage run (this machine, a container, which image)? | the **environment** file and its component | picks the component by the environment's type name |
| Which model, endpoint, price or extra files does this setup use? | the **arm** | overlays the arm's settings on the stage's `run` block without reading them |
| Did the stage pass? | the stage itself, by writing `status` | reads `status` (`pass`, `fail`, `error`, `skipped`) and `summary`, nothing else of the result |
| How many tries, how long may a task take? | the flow (`max_tries`, `task_timeout_seconds`) | counts tries and watches a clock |
| How much may a model spend? | the stage that spends | nothing: it has no token or cost rule |
| What happened? | the **record** | writes it as the stage said it, and never judges it |

The result: a new language, a new kind of check, a new model provider, or an experiment with no model at all needs **no change to the runner**.

## 3. The kinds of file and how they connect

Every file is a *kind* with the same four fields (`kind`, `version`, `name`, `spec`). Field by field: [files reference](reference/files.md).

```mermaid
flowchart LR
    Suite -->|"names the blueprint it runs on"| Blueprint
    Blueprint -->|"names its default flow"| Flow
    Flow -->|"lists, in order"| Stage
    Stage -->|"runs in"| Environment
    Treatment["Treatment<br/>(the file of an arm)"] -.->|"turns a stage off<br/>or overrides its settings"| Stage
    Stage -->|"writes when it ends"| Result["stage-result<br/>(result.json)"]
    Runner -->|"writes while it runs"| State["FlowState, record, Provenance"]
```

A solid arrow means "refers to". The dotted arrow is the arm: it never adds a stage or changes the order, it only changes a stage the flow already has.

| Kind | Lives in | Role |
| --- | --- | --- |
| `Suite` | the suite folder | the content; names one blueprint |
| `Blueprint` | the blueprint folder | the default flow, where the task text goes, and what a suite must supply (`needs`) |
| `Flow` | the blueprint | the stages in three phases (`setup` once, `task` for every task, `finish` once), the loops, and per stage the folders it may `read` and `write` |
| `Stage` | the blueprint | one step: its environment, its command, its time limit, its retry rule |
| `Environment` | the blueprint | where a stage runs: this machine or a container |
| `Treatment` | an arm folder (`treatment.yaml`) | what differs in this setup. The arm is the named setup; the treatment is its file |
| `stage-result`, `FlowState`, `Provenance` | written during a run | what a stage said; where the run is; the hashes of what was frozen |

## 4. How a suite and a blueprint fit

A suite and a blueprint are written by different people at different times. They meet in one place: the **workspace**, one shared folder tree for a run. Both sides agree on folder names, and that agreement is the whole interface between them.

```mermaid
flowchart LR
    subgraph suite["Suite: supplies folders"]
        S1["prompts/<br/>the public brief"]
        S2["files/checks/<br/>the hidden checks"]
        S3["tasks/<br/>one text per task"]
    end
    subgraph ws["Workspace of one run"]
        W["task.md<br/>prompts/<br/>checks/<br/>code/<br/>feedback/"]
    end
    subgraph bpn["Blueprint: declares needs and access"]
        N["needs: prompts, checks"]
        F1["stage agent<br/>reads task.md, prompts, feedback<br/>writes code"]
        F2["stage gate<br/>reads code, checks<br/>writes feedback"]
    end
    S1 -->|"copied in as prompts"| W
    S2 -->|"copied in as checks"| W
    S3 -->|"only the current task, as task.md"| W
    N -.->|"these folders must exist"| W
    W -->|"only the listed folders"| F1
    W -->|"only the listed folders"| F2
```

- The blueprint **declares** the folder names it needs (`needs`). The suite **supplies** them (`files` in `suite.yaml` says which suite folder becomes which workspace folder).
- The compiler checks the pair before anything is created: every needed folder is supplied, every folder a stage reads is provided by the suite or by an earlier stage, no stage writes into suite data, no stage is listed twice. A bad pair is exit 3, with every problem listed ([check codes](reference/observability.md#5-check-codes)).
- The runner puts only the **current** task's text in the workspace, so a stage never sees a later task.
- A suite never holds a flow, a stage or an environment. Changing how an experiment runs never touches its tasks and checks, and one blueprint serves any number of suites that supply what it needs.

Blueprints make this easy for the suite author: a blueprint is a ready-made, tested set of stages, programs and images for one kind of experiment, so a suite author writes only content. The tool itself ships one dummy blueprint; the real ones live in their own repository.

## 5. What happens, from files to results

```mermaid
sequenceDiagram
    actor U as You
    participant C as Compiler
    participant E as Experiment folder (on disk)
    participant R as Runner
    participant V as Environment component
    participant P as Stage program
    U->>C: build (a suite and its blueprint)
    C->>C: check that they fit
    C->>E: copy and freeze both, prepare images, save hashes
    U->>R: run an arm
    R->>E: read the frozen copy only
    R->>R: apply the arm, compile, show the access plan
    U-->>R: confirm the plan
    R->>E: freeze the arm, save the flow's hash
    loop every task, every stage
        R->>V: call one stage (command, folders, variables, time limit)
        V->>P: start it
        P->>V: write result.json (status, summary, details, usage)
        V->>R: report how it ended (exited, timed out or crashed)
        R->>E: hide secrets and paths, then record as written
    end
    R->>E: save run state, git snapshots and results
    U->>R: report
    R->>E: write REPORT.md from the record
```

- **`build`** turns two folders into one frozen experiment, once. It checks the pair, copies the suite and the whole blueprint into `snapshot/`, prepares every environment (a container builds its image) and checks the machine.
- **`run`** makes the arm the first time (its folder is checked, and frozen when you confirm the plan), then runs it. Running the same command again resumes. It never reads the original suite or blueprint folders.
- **`report`** reads only the record, so it can run at any time, also on a stopped run.

## 6. The runner

### One stage, then the next

```mermaid
flowchart TD
    A["Take the next stage of the flow"] --> B{"Did the arm turn<br/>this stage off?"}
    B -->|"yes"| S["Record it as skipped<br/>(it counts as passed)"]
    B -->|"no"| C["Call the environment<br/>and wait for the result"]
    C --> D["Read the result:<br/>only status and summary"]
    D --> E["Hide secrets and paths,<br/>record the result as written"]
    E --> F{"status?"}
    F -->|"pass"| G["Continue with the next stage"]
    F -->|"error: the stage itself broke"| X["Stop the task now<br/>(a stall: everything is kept)"]
    F -->|"fail: the work is not good yet"| H{"Tries left in<br/>this loop?"}
    H -->|"yes"| R1["Start this loop again, from its first stage<br/>(the next try)"]
    H -->|"no"| R2["This loop has failed:<br/>the loop around it starts its next try.<br/>If there is none, stop the task (a stall)"]
    S --> G
    G --> I{"More stages in<br/>this task?"}
    I -->|"yes"| A
    I -->|"no"| J["Save the task: a git snapshot of the<br/>folders stages may write"]
```

A **loop** repeats its stages until all of them pass; a loop can hold loops. A stage outside any loop only has its result recorded: a `fail` there repeats nothing. A **stall** stops the run and keeps everything, and the same command resumes it. The cases are drawn in [how loops work](concepts/loops.md).

### What the runner owns

- **Order and loops:** the stages in order, and `loop` groups, each with its own `max_tries` (10 when left out).
- **Two limits that need no result:** a try limit per loop and a time limit per task. The runner only counts and watches a clock. A limit stops a task and says why; it is not a fail.
- **Retries:** a stage can be started again after an error or a timeout, as its stage file says, from a clean copy of its folders. A `fail` is never retried this way; that is what the loop's next try is for.
- **State and snapshots:** a small `FlowState` file, separate from the logs, says where the run is. After each task, the folders that stages may write are saved in a git folder kept outside the workspace. A stalled task restarts from the snapshot taken when it began.
- **Recording:** one line per stage run in `record.jsonl`, with the stage's own words. A mandatory last step hides secrets in the whole run folder.
- **Locks:** only one process may work on a given run at a time.

### What the runner never does

It never opens a stage's `run` block, never reads a result's `details` or `usage`, counts no tokens, prices nothing, names no stage, and has no command-line flag that changes a stage. Whatever stages report under `usage` is stored as it came, and the report adds the numbers up by name.

## 7. The stage contract

Between the runner and any stage sits one narrow, language-neutral interface, so a stage can be written in any language and run anywhere an environment component exists.

```mermaid
flowchart LR
    R["Runner"] -->|"Call: the command, the folders to expose,<br/>the variables, the time limit"| V["Environment component"]
    V -->|"starts the program with only those folders"| P["Stage program"]
    P -->|"writes result.json"| V
    V -->|"Outcome: it exited with a code,<br/>timed out, or crashed"| R
```

| Direction | What crosses |
| --- | --- |
| runner to stage | the current task (`AGENTTRIAL_UNIT`), the try and attempt numbers, the workspace and result folders, the results of earlier stages that the flow lists, and the variables of the stage's own `run` block |
| stage to runner | one `result.json`: `status`, a one-line `summary`, and optional free-form `details` and `usage` |
| environment to runner | an outcome: it exited (with its exit code), timed out, or crashed |

An environment component offers six small operations: check that a `run` block is valid, list what it needs from the machine, prepare (for a container: build the images), describe itself for the access plan, say which access limits it can enforce, and run one call. Two components ship with the tool, `host` (this machine) and `container`. A third kind, such as a remote machine, is one more component registered by its type name. The runner does not change.

A missing, broken or too-slow result is an **infrastructure error**, never a task fail, so a broken machine cannot look like a bad model.

## 8. Access and isolation

All stages of a run share **one workspace**. The flow lists, per stage, the folders it may `read` and `write`, and the earlier stages whose results it receives. The plan prints this as a table before anything runs, and you confirm it.

- **Hidden checks stay hidden by listing, not by trust.** The stage that writes the code does not list `checks`, so in a container that folder is not mounted at all.
- **The container environment enforces** the read and write lists (only listed folders are mounted), a read-only root file system, no extra capabilities, and no network unless the stage's `run` block asks for it. Secrets reach a stage by **name** (`-e NAME`); no part of the tool holds or prints a value.
- **The host environment enforces nothing.** A stage there can reach anything the user can. The flow must say so (`unenforced`), and the plan warns. Use it only for trusted, harmless stages.
- **Scrubbing** replaces local paths as each stage ends. One last mandatory step hides secret-looking values everywhere in the run folder, best effort. A **canary** is a fake secret the runner plants in a folder: if it shows up in anything saved, it is recorded as a finding, which proves the check works.

The threat model in short: a stage is trusted to try, not to behave. Isolation and scrubbing limit the damage; they are not a guarantee against a determined stage on the host.

## 9. Experiments, arms and runs on disk

```mermaid
flowchart TB
    EXP["Experiment: one folder under your runs root,<br/>built once from one suite and one blueprint"]
    EXP --> SNAP["snapshot/<br/>the frozen suite and blueprint, never edited"]
    EXP --> ARMS["arms/ARM/<br/>the frozen folder of each arm"]
    EXP --> RUNS["runs/ARM/RUN/<br/>state, record, results, git snapshots, REPORT.md"]
    EXP --> WS["workspaces/ and code/<br/>the work in progress, and a clean copy of the code"]
    ARMS -->|"an arm has one or more runs"| RUNS
```

- An **arm** is the flow plus one treatment, frozen when it first runs. It can change settings in a stage's `run` block, turn a stage off, and add files and folder access. It cannot add a stage or reorder the flow, which is why two arms of one experiment differ in exactly what their folders say.
- A **run** is one replicate of an arm (`run-01`, `run-02`, ...).
- A **fork** is a new run that starts from another run's workspace after a chosen task, in the same experiment or another one.
- Frozen things never change. A different suite or blueprint for an existing experiment, or a different folder for an existing arm, is refused (exit 5). To test something else, make a new arm.
- Every file kind has a versioned schema. Released schemas are frozen by a hash snapshot, and a change needs a new version and an ADR.

## 10. Where to change what

| You want to ... | You change | Does the runner change? |
| --- | --- | --- |
| support another language | a blueprint: its stage programs and images | no |
| add a stage (a judge, a linter, a report) | a stage file, and a line in the flow | no |
| try a different model, a guide, a setting | an arm folder | no |
| change how many tries a task gets | `max_tries` in the flow, or `--max-tries` for one run | no |
| make a different flow shape | the flow file (nest loops, drop a stage) | no |
| add a kind of environment (a remote machine) | a new environment component, registered by type name | no, only the list of components in the composition root |
| let the runner read one more field | `contract.py` and its test list, in a reviewed change with an ADR | yes, and deliberately hard |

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
    CLI["flowio: the command line<br/>(the composition root)"] -->|"imports"| IO["flowio: loading files, experiments,<br/>report, container component"]
    IO -->|"imports"| CORE["flow: compile, runner, loops,<br/>scrubbing, host component"]
    PROG["Blueprint programs"] -.->|"import nothing from agenttrial:<br/>they run inside images"| CORE
```

The **composition root** is the one place that wires the pieces together: it decides which environment components exist (`flowio/registry.py`). Nothing else chooses them.

| Module (in `flow/`) | Job |
| --- | --- |
| `compile`, `model`, `arm`, `kinds`, `paths` | check the pieces, apply an arm, produce one frozen, hashed flow |
| `runner`, `loops`, `stagerun`, `attempt` | run the stages in order, the loops, one attempt of one stage |
| `environment`, `host`, `process` | the environment contract and the host component |
| `recording`, `state`, `snapshot`, `scrub`, `redact` | the record, the run state, git snapshots, scrubbing |
| `plan`, `preflight`, `contract` | the access plan, machine checks, the reviewed list of fields the runner reads |

The direction is enforced by tests: `flow/` never imports `flowio/` (checked with import-linter), the runner uses only fields on the reviewed list, and blueprint programs import nothing from `agenttrial`.
