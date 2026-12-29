# 1.0.0 work area (proposed)

**Just want to run something? Go to the [quick start](guides/quickstart.md).**

Everything for the 1.0.0 rewrite is built in **new folders** (this one, and `docs/design/flow-v1/`) so the existing docs stay untouched as the reference until the end. Nothing here is binding. On the merge day, what is accepted replaces the old folders in one step.

## Where things are

| What | Where | Status |
| --- | --- | --- |
| Design record: golden rules, decisions with reasons, rejected options, plan | [RFC-0004](../design/0004-flow-runner-and-stage-model.md) | Draft |
| **Scenarios** (the whole picture, start here) | [scenarios.md](scenarios.md) | For review |
| **Proposed ADRs** (step 1, for review) | [adr/](adr/README.md) | Proposed |
| Draft YAML schemas and an example suite (step 2) | [flow-v1](../design/flow-v1/README.md) | Draft, **out of date**: written before ADR-0015 changed access to flow wiring; rewritten in step 2 |
| **Quick start** and commands | [guides/quickstart.md](guides/quickstart.md), [guides/cli.md](guides/cli.md) | New |
| Blueprint (ready-made flow) | [blueprints/longitudinal-python](../../blueprints/longitudinal-python/README.md) | New |
| Full plan, decisions for review | [plan.md](plan.md), [decisions-for-review.md](decisions-for-review.md) | For review |
| Core and contracts with stub stages, tests (step 3) | `src/agenttrial/flow/`, `src/agenttrial/flowio/` | Built |

## Start here: the scenarios

[scenarios.md](scenarios.md) walks fifteen concrete scenarios through the current design and marks each one as working or as a hole. Read it first; it is the quickest way to see the whole picture. The ADRs below are the detail.

## How to review the ADRs

Read them in order. Each says what is decided, what it costs, and which invariants it touches.

| ADR | What you decide here | Invariants touched |
| --- | --- | --- |
| [0013](adr/0013-flow-runner-and-stage-model.md) | The flow knows only names and lists each stage's folders; stages describe themselves; phase 1 is blind; the five role protocols go away | INV-01 restated, INV-03 strengthened, INV-04 changed |
| [0014](adr/0014-stage-interface-and-configuration.md) | A stage is configured only by arguments and env vars; `/workspace` paths, `/result`, `/results/<stage>`; usage is self-reported | |
| [0015](adr/0015-access-enforcement.md) | One workspace; the flow lists which folders each stage may read and write; results kept by the runner; enforced by the environment; the access matrix is shown and confirmed before the run | INV-07 re-expressed |
| [0016](adr/0016-recording-rules.md) | Scrub everything and record findings (never values); record verbatim | INV-08 strengthened, INV-09 and INV-10 kept |
| [0017](adr/0017-environments-containers-and-requirements.md) | Environment kind and contract; container rules; mandatory requirements and preflight; CI with no skip | INV-02 kept (adapters import only contracts) |
| [0018](adr/0018-arms-and-freeze.md) | A treatment changes stages; the whole arm is frozen and hashed | INV-06 kept |
| [0019](adr/0019-runner-state-retries-and-brakes.md) | State lives in its own file, not the logs; retry attribute; blind brakes | |
| [0020](adr/0020-yaml-schemas-and-multi-file-suites.md) | YAML multi-file suites compiled into one frozen form; YAML schemas; a new parser dependency | INV-12 changed, INV-05 touched |
| [0021](adr/0021-release-1-0-0-and-deprecation.md) | 1.0.0, old runs recognized and refused, suite upgrade path, deprecation | INV-05 restated |
| [0022](adr/0022-loops-deciding-stage-and-stalls.md) | loops, deciding stage, rounds, stalls, token brake (phase 2) | none |

## Things I need you to look at

1. **Retries and workspace snapshots.** The workspace is shared and persists across tasks. A failed attempt may leave half-changed folders, so the runner may snapshot them. The walking skeleton settles it.
2. **The `Environment` contract** is described in prose in ADR-0017 (`requirements()`, `capabilities()`, `run(request)`). Exact fields are fixed in the skeleton and added to the ADR, as the project rules ask for an ADR before a protocol changes.
3. **INV-05** is rewritten in ADR-0021, and the frozen compatibility corpus needs your hands. Both are deliberate edits of a protected area.
4. **The YAML library** is not chosen. ADR-0020 states the requirement (YAML 1.2, or strict enough to reject the 1.1 surprises).
5. **Phase 2** (deciding stage, loops, ask-fix judge, today's agent loop as a blueprint) has no ADR yet. It arrives before the merge and is the biggest remaining design step.

## Next after your review

Step 2: revise the draft schemas to match the agreed ADRs and review them together. Step 3: the walking skeleton. I will not start either before you say so.

## Schemas and example (step 2)

See [schemas/README.md](schemas/README.md). Review after the ADRs are agreed.

## Walking skeleton (step 3)

Code: `src/agenttrial/flow/` (standard library only, nothing else imports it yet). Tests: `tests/flow/`, run on their own with `uv run pytest tests/flow`.

- **compile**: a parsed suite plus one arm becomes one frozen, hashed flow. It takes parsed data (dicts), so no YAML library is needed yet. The file loader is the next small piece and needs a library choice.
- **plan and preflight**: the access matrix is printed and must be confirmed before anything runs; all machine problems are listed at once.
- **runner (blind)**: runs the stages in order, records every result verbatim, keeps `state.yaml` (JSON, which is valid YAML), per-attempt result folders and git snapshots outside the workspace. It retries only infrastructure errors, stops a task on its time limit, and resumes from its own state.
- **environments**: `stub` (tests, enforces the lists mechanically) and `host` (real subprocess, cannot enforce, so stages say `unenforced`). `container` is not in the skeleton.
- **governance**: `tests/flow/test_flow_architecture.py` checks imports, layers, purity, size, the blind runner, and that every check code is declared, raised and tested.

Not in the skeleton yet: file loader (YAML), container environment, CLI commands (need your approval), forks, phase 2 (deciding stage, loops).
