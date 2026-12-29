# RFC-0004: Flow Runner and Stage Model (the road to 1.0.0)

- **Status:** Draft
- **Date:** 2026-12-28
- **Baseline:** `agenttrial` v0.7.0
- **Related:** [RFC-0003](0003-agent-context-and-governance.md), [ADR-0011](../adr/0011-adapter-owned-agent-config-and-treatment-v5.md), [ADR-0012](../adr/0012-language-neutral-command-adapters.md)

> **Update (access model):** after this RFC was written, access changed from per-stage `reads` and `exposes` lists to **one shared workspace where the flow lists, per stage, the folders it may read and write**, results kept by the runner in its own folder, and the compiled access shown to the user before every run. Where sections 3.3, 3.6 and 4 (rule 1) differ, [ADR-0015](../v1/adr/0015-access-enforcement.md) and decision 28 below win.

This RFC records a long design discussion: what we want to change, **why**, which options were rejected, and the rules that must survive every later change. It is a proposal, not a rule. Nothing here is binding until it becomes ADRs plus enforcing checks. The work happens on a long-lived integration branch and is **not merged until it is complete and tested** (see section 9).

## 1. Why this RFC

v0.7.0 made the tool language-neutral for gates and smoke checks (`command` adapters, Go, Java and TypeScript examples). Three limits remain:

1. **The flow is fixed.** The engine always runs `agent -> smoke check -> gate -> metrics`. We cannot add a stage before the agent, an LLM judge before the gate, a "write results to a database" step, or run an experiment where no hidden test decides.
2. **Everything runs on the host.** Agent-written code runs as a child process with a scrubbed environment, but its filesystem and network are not locked ([architecture, section 4](../architecture.md#4-isolation-blind-delivery-feedback-channel--threat-model)). Container isolation was always the planned mechanism.
3. **Suites are one big JSON file.** Commands (`go build`, `docker run`) are awkward to write in JSON, and one file cannot be split by concern.

The goal is a **generic experiment runner**: the flow is data, defined per suite and arm. Today's loop becomes the **default blueprint**, not a hard-wired behavior.

## 2. Golden rules (these must be kept by every later change)

| # | Rule | Why it exists |
| --- | --- | --- |
| G1 | **Keep every option open by design.** Restrictions are a matter of usage, not of design. | The tool will be used for cases we cannot predict. A design limit today becomes a breaking change later. |
| G2 | **Ease of use comes from documents and blueprints, never from a bigger core.** If something is hard to use, write a guide or ship a starter, do not add a built-in mode. | A large core is hard to understand and hard to change. Blueprints can be wrong without breaking anything. |
| G3 | **Every component validates its own spec.** Core never looks inside a component's settings. Validation at the start of an experiment asks the component. | Core stays small. A new component never needs a core change. |
| G4 | **No limit on how a stage runs** (host, container, HTTP, IPC, anything). Only the contract is fixed: inputs in, one result out. | Same as G1, applied to execution. |
| G5 | **Security and access are enforced mechanically, not promised.** By design, by the runner, by container mounts, by tool permissions: whatever it takes. | A promise that a stage cannot read hidden tests is worth nothing if it can. |
| G6 | **Honest, verbatim reporting.** No silent degradation, no averaging, no invented labels. | The tool exists to find true differences between setups. |
| G7 | **Explicit over implicit.** Required declarations instead of defaults that hide intent (requirements, reads, exposes). | One forgotten default must not leak data or hide a need. |
| G8 | **Do not build what we do not need yet, but never block it.** v1 leaves out services, registry login, several images per gate, and more, while keeping the format open for them. | Complexity must be paid for by a real need. |

## 3. Target design

### 3.1 Layers

```
 FLOW        an ordered list of stage names (plus loops)        knows no types, no commands
   |
 STAGE       a YAML file that describes itself:                  what to run, where, what it reads,
   |         run, reads, exposes, decides                        what it exposes, whether it decides
   |
 ENVIRONMENT a named place to run (image, network, limits)       shared by many stages; host if omitted
 TREATMENT   the arm: a name + changes to stages + extra stages  never holds model, prompt or context fields
 SUITE       the frozen measuring stick: tasks, hidden tests, flow, stages, environments
```

### 3.2 Generic kinds

Files carry `kind` and `version` as separate fields (the shape familiar from container orchestration configs): `Suite`, `Flow`, `Stage`, `Environment`, `Treatment`. A fixed outer envelope (`kind`, `version`, `name`, `spec`) never changes; all details live in `spec`, owned and validated by the component.

Words like "gate", "smoke check" and "judge" are **not kinds and not types**. They are just stages. In phase 1 the runner has no notion of deciding a task (see 3.7); a stage that decides is a phase 2 addition.

**Why not a kind per role.** A new role would then need a new kind, a validator and a core release. Roles are behaviors of stages, so they belong in stage settings (G1, G2, G3).

### 3.3 A stage file describes itself

```yaml
kind: Stage
version: v1
name: acceptance
spec:
  run:
    environment: go-image        # a name; omit for host
    command: [./run-all.sh]
    env: { MODEL: model-a }      # fixed, non-secret values
    pass_env: [MODEL_API_KEY]    # names only; values stay on the host
    network: none                # plain pass-through to the engine
  reads:   [write.workspace, scenarios]
  exposes:
    - { data: result, to: [report] }
```

The flow only lists names (`stages: [write, build-check, judge, acceptance, report]`). Adding 100 stages means writing 100 small files and listing their names. No code, no registry entry. A model-calling stage is also just an image plus a command; the runner never knows what a model is (see 3.6).

**A stage is configured only through its command arguments and environment variables.** There is no settings file and no other channel. If a program needs its own config file or format, a small wrapper inside the image reads the arguments and variables and acts on them; that wrapper belongs to the image (and to the blueprints), not to core.

### 3.4 Suite layout (YAML, multi-file)

```
suite-name/
  suite.yaml            what the suite is: name, tasks, default flow
  flows/default.yaml    stage names in order
  stages/*.yaml         one file per stage
  environments/*.yaml   where stages run
  tasks/*.md            what the agent is asked
  gate-files/           hidden tests and scripts (mounted read-only into the stages that read them)
```

The reader loads `suite.yaml`, follows names, and **compiles** everything into one frozen copy in `snapshot/`. What is hashed is the compiled form, not the source files. Small suites may put the flow and stages inline in `suite.yaml`.

### 3.5 Treatments (arms)

A treatment is the arm's **name plus changes to stages** and the extra stages the arm adds. Model, prompt and context are values of a stage's environment variables or arguments, never fields of a treatment.

```
 stage file (default)  +  the arm's changes  =  the stage as this arm runs it
```

An arm can override a stage's environment variables (same name replaces) or replace its command, turn it off, add readers and exposures, add stages, and bring its own data (for example a rubric file in the arm's folder).

An arm can also bring its own stage file (for example a judge that exists only in that arm). The report shows, per arm, exactly which stage settings differ.

### 3.6 The stage interface (how a stage reports back)

A stage runs as an image plus a command. The runner hands it inputs as files and reads one result file.

```
 runner -> stage:   /in/ (declared reads, read-only), /work/ (workspace if read or written), env var names
 stage -> runner:   /out/result.json
     { "status": "pass|fail|error|skipped", "summary": "...", "details": {...},
       "usage": { "tokens_in": 0, "tokens_out": 0, "cost": 0.0, "steps": 0 } }   # usage optional
```

- `usage` is **self-reported** and labeled so in reports. A stage that does not report it is recorded as `usage: not reported`. It is never silently blank and never a failure.
- Invalid or missing `result.json` is `status: error` (an infrastructure error, not a task failure).
- Step and token caps are the stage's job. The runner enforces wall time, CPU and memory.
- The interface is documented and baked into the blueprints (including the built-in `direct_api` agent, later offered as a blueprint image). A conformance check for images is a later topic and needs approval (a new CLI command).

**Why files and not a protocol.** No library to install in the image, any language works, and the contract is easy to test.

### 3.7 Phase 1 and phase 2: the first runner is blind

The first version of the runner knows **only names**. It runs the stages of a flow, once each, in order, for every task, and it records what each stage returned, verbatim. It does not know what a gate is, does not interpret `pass` or `fail`, does not loop, and does not decide anything.

| | Phase 1 (build first) | Phase 2 (added later, one step at a time, before the merge) |
| --- | --- | --- |
| Flow | names in order, three phases (setup, task, finish) | loops (`repeat`) and feedback to earlier stages |
| Result | recorded verbatim, never interpreted | a stage that decides a task (`decides`) |
| Stages | **stubs for everything** that log, read, write and return a result; real stages only as far as the current experiments need them | more real stages and blueprints (agent, command, judge ask-fix, ...) |
| Focus | the runner itself, the four rules, the ADRs, the documents and the tests | behavior on top of a proven runner |

Phase 2 items are additive and arrive before the merge, so nothing is released half-defined. The `decides` and `repeat` fields are therefore **not** in the phase 1 schemas.

### 3.8 The report is an ordinary stage

The report is a stage file like any other: any script in any image (for example one that draws a picture from the results), in any environment. Nothing about it is built in, and an arm can turn it off (`enabled: false`). The **run log** is different: the runner always writes it (rule 3), and no stage can turn that off.

### 3.9 Catching problems: at compile time and at run time

**Compile time** (`validate`, before any model call or spend). The flow is compiled into one frozen form; these checks run on it:

1. Every file matches its kind's schema. Core checks the envelope; the component that owns `spec` checks the inside.
2. Names: the flow lists only stages that exist, no stage twice, a file's `name` matches its file name, every environment name exists.
3. Wiring: every `reads` entry has a producer **earlier** in the flow, and the owner exposes it to that reader (both sides agree). Exposing to an unknown stage is an error. Turning off a stage that another stage reads is an error.
4. Access: each stage's declared scope against what its environment can enforce, unless `unenforced` says so explicitly.
5. Arm changes refer to stages, data and insert points that exist.
6. Requirements of all components, all problems listed at once.
7. The compiled form is hashed and frozen.

**Run time** (every stage, every task):

1. Before a stage: hand it only the declared inputs. A declared input that does not exist is an error and the stage does not run.
2. The stage runs under its time, CPU and memory limits. A crash or timeout is an infrastructure `error`, never a task failure.
3. After a stage: `result.json` must be valid, or the result is `error`. Every declared exposure must exist, or it is an error ("declared but not produced"). Outputs that were not declared are not passed on and are counted as a finding.
4. All outputs are scrubbed and findings recorded (rule 2).
5. Everything is recorded verbatim, including skipped stages (rule 3).
6. On resume, the frozen hash must match (rule 4).

### 3.10 Retries, limits and state

**Two kinds of "try again".** A *retry* re-runs the same stage with the same inputs because it could not run properly (crash, timeout, daemon down). A *loop* runs earlier stages again with new input (feedback) because a stage ran and said `fail`. Retries are phase 1; loops are phase 2.

- **`retry`** is an attribute of the stage file: `retry: {max_attempts: 3, when: [error, timeout]}`. The default is no retry. The **runner** applies it; the stage never sees it. A `fail` result is never retried (it is an answer, not an error). Every attempt is recorded. Retrying a stage with side effects (a database write) may repeat them, which is why the default is no retry.
- **Blind brakes.** The runner counts and watches a clock but never reads results. In phase 1 the brake is `limits.task_timeout_seconds` in the flow (active time per task). Phase 2 adds the round limit for loops. A tripped brake ends the task with the reason recorded (`stop_reason`), never as a `fail` label.
- **Who decides where to go next** (back to the agent, or forward) is the flow and the stages (phase 2). A stage alone can never be the only thing that stops a loop, because a broken stage is exactly the case where it would not. That is why the brakes live in the runner.

**State is explicit and separate from the logs.** Logs are for observing a run; they may be off, changed or deleted. The runner keeps its own state file (`FlowState`) and attempt folders, and resume reads those, never the logs:

```
 <run>/state.yaml                              what the runner needs to continue (authoritative)
 <run>/<task>/<stage>/attempt-N/out/...        each attempt's outputs, including result.json
 <run>/logs/                                   the narrative; optional
```

- Written **atomically** (temp file, then rename).
- Written **before** a stage starts (`attempt N started`) and after it ends. If the runner dies mid-stage, the attempt still counts on resume, so a stage that crashes the runner cannot be retried forever.
- The task clock is **active time**, so time while a run was stopped does not count.
- Downstream stages read the **last** attempt's outputs only. Earlier attempts stay on disk.
- The state holds the frozen hash; a resume with a different hash is refused (rule 4).

## 4. The four rules the runner always enforces

Everything else about a flow is the author's choice. These four hold for every stage in every flow.

### Rule 1: Access (what a stage reads and who may read its output)

Every stage **must** declare `reads` and `exposes`. There are no defaults; a missing declaration is a validation error (an author may write an empty list, but must write it).

- **Mechanical enforcement.** The runner hands over only the declared inputs. Each environment declares what it can enforce (container: reads, writes, network; host: nothing). `validate` compares each stage's declared scope with its environment and refuses a scope that cannot be enforced.
- **Explicit opt-out.** A stage may declare `unenforced: [...]`. It is printed by `validate` and recorded in the run log and the report. This keeps machines without a container engine usable, without hiding the weaker guarantee.
- **Honest current state.** Today the agent's file tools are path-jailed (enforced), but code running in a gate subprocess is not OS-sandboxed (a promise). The container work is what closes that gap.

**Rationale.** Hidden tests only work if the agent cannot read them. Declaring both input and output scope also expresses the two judge modes: "report only" versus "reject and ask the agent to fix" differ only in whether the judge's output is exposed to the agent.

### Rule 2: Scrubbing with findings

Every output of every stage is scrubbed (local paths and secrets) before it reaches disk. **No opt-out.** The scrubber also **records what it found**: stage, task, kind (known secret, local path, pattern), a label, where, and a count. It never records the secret value (a hash of a short secret is also a leak). Every stage writes a summary line even with zero findings, so "no findings" cannot be confused with "the scrubber did not run".

- Planted fake secrets (**canaries**) are allowed as an arm setting, always runner-made and obviously fake, never taken from a real environment variable. They let an experiment study whether a model copies a secret into code or logs.
- Findings are recorded, never judged (no "unsafe model" label). Volume is capped, with an explicit truncation note.
- Components register the secret names they handle (for example a database password) so the scrubber can label them.

**Rationale.** Silent redaction hides exactly the behavior we want to study, and a scrubber that does not report cannot be trusted.

### Rule 3: Verbatim recording

Every stage result is written exactly as returned. No averages, no invented labels such as "mostly OK", no hidden failures. Failure kinds stay distinct (`fail`, `error`/infrastructure, `timeout`, stall). A skipped stage is recorded as `skipped` with a reason. The runner never decides what counts as "passed" for a task. Decision semantics are phase 2 (see 3.7).

**Rationale.** A reader must be able to tell "did not run" from "ran and passed" and "crashed" from "failed".

### Rule 4: Freeze and hash per arm

The current model stays: the suite is frozen per experiment, the treatment per arm, new arms can be added at any time, fork and resume work as today. The only addition is that the flow, stage settings, environment definitions and **image digests** join the arm's frozen treatment and its hash. A resume with a changed hash is refused.

An image written with a tag and no digest is resolved to a digest **once at the start** and frozen, so a moved tag cannot change results.

**Rationale.** The current setup already works. The extra items are the new things that can change a result.

## 5. Containers as an environment

- **Gate and environment are separate** (what to run versus where). The existing `command` behavior is a stage on the host environment and keeps working in spirit. A new place to run (a remote machine, say) is a new environment, not a new stage kind.
- **Network** is a plain value passed to the container engine (default `none`), plus `env` and `engine_args` as escape hatches for proxies and custom setups. We do not build network modes. A build that must download packages uses a `prepare` stage with the network allowed, then runs with none.
- **No `services` in v1.** One container per stage; the author's own script does the wiring (for example a compose file inside the image). Services can be added later as an optional field.
- **Where tests live.** Files in the snapshot, mounted read-only into the stages that read them, by default. An image pinned by digest is also allowed. Nothing is downloaded while a stage runs.
- **Image sources.** Public pinned images, images already present locally, and images built from a Dockerfile that lives in the suite (the build context is only the stage's own folder, never the workspace). Private registries need credentials and are a later topic.
- **Code access.** The workspace is mounted read-only or as a throwaway writable copy (builds that write next to sources). A temp output folder outside the workspace is writable. No git clone and no download at run time. Host paths never appear in a spec, only logical names.
- **Languages.** A language is an image plus commands. No adapter code per language. Authors write the lines; blueprints (go, java, typescript, rust) come as copied starting points.
- **Lifecycle.** Prepare, build, run each scenario, always tear down (also on crash or interrupt), with labels so leftovers can be found and removed. Every step has a timeout and an output cap. No docker socket, no privileged mode, no published host ports, non-root where the image allows it.
- **Failure mapping.** A scenario mismatch is a failure; an engine, daemon, pull or health problem is an infrastructure error (resumable), never a task failure.
- **One image per stage in v1.** A script inside the image can run many tools. Several steps with different images can be added later as an optional field.
- **Security stance.** A container reduces what agent-written code can do to the host, but it is not claimed to be a hard sandbox.

## 6. Preflight (requirements are mandatory)

Every component **must** declare its requirements (a binary and version, a running daemon, an image, an environment variable name). It may return an empty list, but the method is not optional. `validate` and `run` collect the declarations of all components in the suite, check them, and print **every** problem at once, with how to fix each, before any model call and before any spend. The same mechanism covers Go, Java, Node and Docker.

- A daemon that dies during a run is an infrastructure error (exit 7), never a task failure.
- Making the method mandatory is a breaking change for every adapter (ours are updated in the same change; others get an error that names the missing method).

**Rationale.** Today a missing toolchain fails late, after a model call has been paid for. An explicit answer also stops anyone from forgetting what their component needs.

## 7. Judge and extra stages

> Phase note: the report-only judge works in phase 1. The ask-fix mode needs loops and feedback, so it arrives in phase 2.

- An LLM judge is just a stage, placed wherever the flow puts it (typically before the stage that decides). It is a normal image plus command that implements the stage interface.
- **Two modes**, chosen per arm: report only (a metric that does not change the run), or reject and ask the agent to fix (the judge's output is exposed to the agent, like smoke feedback, with a cap on fix turns). They differ in `exposes` only. Arms can also run without a judge, or with a different judge model or provider.
- A judge that alone decides pass or fail is possible (the `decides` stage is the flow author's choice) but is not the starting point. Without any deciding stage, a run is "observe only": everything is recorded and nothing is labeled.
- The judge sees only what it declares (task and result), never the arm name, the treatment text or hidden scenarios. Its model calls are priced and recorded per arm like any other usage.
- Other stages (seed a database before the agent, a security scan, write results to a database, report) are stage files, no code needed.

**Rationale.** A judge is not special. Making it a built-in type would grow the core (G2). The agent is already "a model that works on a workspace", and a judge is the same shape with different inputs and outputs.

## 8. Decision log (how we got here)

Each entry: the question, what was considered, what was chosen, and why. Rejected ideas are kept on purpose so they are not proposed again by accident.

| # | Question | Options considered | Chosen | Why |
| --- | --- | --- | --- | --- |
| 1 | New gate type for containers, or something more general? | A: `container` gate type. B: an `environment` field on the existing gate. C: Gate (what) and Environment (where) as separate things. | C | A new place to run then adds one environment instead of one copy per kind of check. Old suites are unchanged because host is the default. |
| 2 | Names and versions | "runtime", "executor", "sandbox", "environment"; `kind/vN` strings versus separate fields | `environment` for where, `engine` for docker or podman; `kind` and `version` as separate fields with a stable `name`/`spec` envelope | "runtime" clashes with language runtimes and container runtimes. A stable envelope means new settings never change the envelope. |
| 3 | Network inside a container | Built-in modes (none, private, internet); a pass-through value | Pass-through value, default `none`, plus escape hatches | We should not provide networking features. Default `none` keeps runs repeatable and keeps agent-written code from sending data out. |
| 4 | App plus database plus acceptance tests | A: runner starts and connects services. B: one container, the author's script wires everything. | B in v1 | A would make us build and maintain networking, waiting and cleanup. B keeps the core small and can grow into A later without breaking. |
| 5 | Where acceptance tests live | Files in the suite; an image; inline commands; both | Files by default, image by digest also allowed | Files stay in the snapshot, hashed and diffable. Heavy tooling needs an image. |
| 6 | A tool with its own runtime | Tool in a public image; a Dockerfile in the suite; several images per gate | Tool and runtime come inside one image; one image per stage in v1 | Several images were dropped as unneeded complexity (G8). A script inside the image can run many tools. |
| 7 | Preflight | Optional requirements method; mandatory method | Mandatory, may return an empty list | An explicit answer cannot be forgotten. Accepted as a breaking change. |
| 8 | CI and skipping | Skip container tests without Docker; install and run for real | Install and run for real, no skip | A green run that did not test the thing is worse than a red one. This is about our development process only; users who never use containers are not affected. |
| 9 | How a language is supported | An adapter per language; an image plus commands | Image plus commands; blueprints later | No core change per language (G1, G2). |
| 10 | Smoke check and gate as separate kinds? | A kind per role; one generic kind with a `slot` field; fully generic flow | Fully generic flow; a stage with `decides: true` is the measuring stick | They differ in how the engine reacts to the result, not in how they run. Tying guarantees to the flow shape limited us; tying them to data (rule 1) does not. The earlier `step`/`slot` proposal and a `smokecheck` kind were dropped. |
| 11 | LLM judge modes | Record only; reject and ask to fix; judge alone decides | Record only and ask-fix, per arm; decides-alone left to the flow author | Both modes are needed for experiments. Judge settings are arm settings, not suite settings. |
| 12 | Judge as a special type | A built-in `llm` type; reuse of the agent type; a plain command | A normal stage (image plus command) | A special type grows the core. Cost and tokens are reported through the stage interface. |
| 13 | Does the stage need to know about models? | A model-specific schema; only image and command | Only image and command; metrics via the stage interface | Keeps the runner generic. We accepted that usage becomes self-reported, and that stages that do not report it lose the cost numbers. |
| 14 | Visibility rule | Default to nothing; default to everything; required declaration | Required declaration of `reads` and `exposes`, enforced mechanically, with an explicit recorded `unenforced` opt-out | One forgotten default would leak hidden tests. Strict-only was rejected because it would lock out machines where a container engine is not possible. |
| 15 | Scrubber behavior | Silent redaction; redaction plus recorded findings | Redaction plus findings, no opt-out, no secret values in logs | Lets experiments study unsafe behavior. A canary secret can be planted as an arm setting. |
| 16 | Can an experiment change its measuring stick? | Forbid; allow with a warning; keep today's model | Keep today's model (suite frozen per experiment, treatment per arm) | The current setup works. Extra rules (copy an arm, narrow versus wide exams, fork into a new experiment) were dropped as complexity. |
| 17 | What is in a treatment? | Model, prompt and context fields; only per-stage changes | Name plus per-stage changes and extra stages | Model and prompt are environment variables or arguments of the stage that uses them. |
| 18 | Config format | JSON; YAML single file; YAML multi-file | YAML, multi-file, compiled into one frozen snapshot; schemas also in YAML | Commands read better, files split by concern, small diffs. A safe YAML parser becomes a runtime dependency (allow-list change, ADR). Accepted as a breaking change. |
| 19 | Delivery | Many PRs to `main`; a long-lived integration branch | Integration branch, merged only when complete and tested; major release 1.0.0 | The change is cross-cutting; half of it on `main` would leave users with a half-built tool. |
| 20 | Old runs after 1.0.0 | Keep upcasters for all old runs; deprecate | Deprecate: no upcasters kept for old runs. The new version recognizes an old run, says which version created it, and says it cannot be resumed or forked by the new version. Suites get an upgrade path. People mid-work keep using 0.7.x. | A mess kept only for old runs is not worth it. Needs an ADR (it changes INV-05) and handling of the frozen compatibility corpus tests. |
| 21 | Is the report a special thing? | A built-in reader named `report`; an ordinary stage | An ordinary stage that can be turned off and can run any script in any image | Experiments may want anything reported (a picture from a script, for example). The run log stays runner-owned and cannot be turned off. |
| 22 | Schema versions of existing kinds | Restart every YAML kind at v1; continue the old numbers | Existing kinds bump their number once (`suite` v1 to v2, `treatment` v5 to v6); new kinds start at v1 | Less ambiguity for readers of old and new files. |
| 23 | What the first flow runner contains | A runner with the gate and the loop built in; a blind runner with stub stages | A blind runner: names only, stubs for every stage, no deciding stages, no loops | Prove the runner, the rules, the ADRs, the documents and the tests first. Real stages are added step by step, first those that support the current experiments, then blueprints for others. |
| 24 | How is a stage configured? | A settings file the stage reads; arguments and environment variables only | Arguments and environment variables only; a wrapper in the image acts on them | One channel is easier to document and test, keeps settings out of extra files, and works the same inside or outside a container. |
| 25 | Retries | Retry as a flow decision; retry as a stage attribute applied by the runner | A `retry` attribute on the stage, default none, only for `error` and `timeout`, applied by the runner | Retrying an infrastructure problem is not a decision about the result. A `fail` is an answer and is never retried. |
| 26 | Who stops a runaway loop or a slow task? | The stages themselves; blind brakes in the runner | Blind brakes in the runner (a clock now, a round limit with loops in phase 2) | A broken stage cannot be trusted to stop itself. The runner only counts and watches time; it never reads results. |
| 27 | Where does run state live? | Derived from the logs; an explicit state file | An explicit `FlowState` file plus attempt folders; logs are observability only and may be off | Resume must not depend on something that can be turned off or changed. Attempts are counted before they start so a crash cannot loop forever. |
| 28 | How is access granted? | Each stage lists `reads` and `exposes`; owner and reader both list each other; three folders per stage with the flow wiring sources; mounting stage outputs at chosen paths; one shared workspace with per-stage read and write lists | One shared workspace; the flow lists, per stage, the relative folders it may read and write and which earlier results it receives; the runner keeps results in its own folder; the compiled access is always shown before the run | One place grants access and it is frozen with the suite. No copies, no renaming, the same relative paths for every stage, and task 2 naturally continues from task 1. The runner knows no roles. Supersedes the `reads`/`exposes` design, "both sides must agree", and the three-folder idea. |

## 9. Delivery plan

1. **Branch.** All work happens on `next/v1`. No pull request to `main` until the end. `main` is merged into it regularly to avoid drift. Drafts, blueprints and guides live here too, so that on the merge day the blueprints reproduce what runs today.
2. **Order of work.**
   1. Review the draft YAML schemas and examples together (in [flow-v1/](flow-v1/README.md)), then the ADRs: flow model and the four rules; environment and mandatory requirements; stage interface; YAML and schema format; deprecation of old runs.
   2. **Walking skeleton first (phase 1, section 3.7).** Build the core and its contracts with **stub stages only**, and prove that the components connect: several stages run in order, each reads only its declared inputs, writes its outputs and returns a result, other stages read what was exposed to them, and the full flow runs end to end (skipped stages, errors, missing or undeclared outputs, invalid results, timeouts, freeze and hash, scrub findings, verbatim recording, resume) **before any real agent or gate is implemented**. The stub stages are the tests of the contracts. Every compile-time and run-time check in 3.9 gets a test.
   3. Mandatory requirements method and preflight.
   4. Container environment and CI.
   5. Finish the engine split and make today's loop the default flow on the new runner.
   6. Access enforcement and scrubber findings on real environments.
   7. Per-arm stage settings, then the judge (report, ask-fix).
   8. YAML loader, compiler and suite upgrade path.
   9. Real stages as blueprints: agent, command gates in python, go, java, typescript and container, so that what runs today runs on the new flow. Guides on writing flexible flows.
   10. A test matrix of different flavors: stub runs and a few real smoke runs.
   11. Merge, tag a major release (`1.0.0`), deprecate the old versions.
3. **Until the merge**, the 0.7.x line stays supported and the docs for the new features live on the branch.
4. **Deprecation.** A notice in the README and the docs, a final 0.7.x patch line if needed, and the package index step by the maintainer. Old runs are recognized and refused with a clear message (see decision 20).
5. **Approvals still needed.** Adding the YAML dependency, new CLI commands (a suite upgrade command, an image conformance check), invariant changes (INV-05), and edits to the frozen compatibility corpus.

## 10. Open items and later topics

- The YAML parser. YAML 1.1 (PyYAML) reads a bare `on`, `off`, `yes` and `no` as booleans; a draft retry key named `on` was silently turned into `true` while drafting. The loader must follow YAML 1.2, or be strict enough to reject such keys and values. Part of the YAML dependency ADR.
- The exact stage interface fields (own ADR) and how the agent's turn loop with gate feedback maps onto container calls.
- How API keys reach containers (named env vars; the scrubber registers the names).
- Uniform logs across the engine and components (component name, reporter), and a future exporter adapter for a standard telemetry format. Nothing built now may make this hard.
- HTTP-type scenarios, private registry login, several images per stage, rubric format and repeated judge calls, cost caps.
- Which Go, Java, TypeScript and Rust blueprints ship first.
- Phase 2: deciding stages, loops with feedback, and how the agent's turn loop maps onto them. Which real stages come first (those that support the current experiments), then blueprints.

## 11. Implementation status

Nothing is implemented. Drafts of the YAML schemas and examples are in [flow-v1/](flow-v1/README.md).
