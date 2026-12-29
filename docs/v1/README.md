# 1.0.0 work area (proposed)

**Just want to run something? Go to the [quick start](guides/quickstart.md).**

Everything for the 1.0.0 rewrite is built in **new folders** (this one, and `docs/design/flow-v1/`) so the existing docs stay untouched as the reference until the end. Nothing here is binding. On the merge day, what is accepted replaces the old folders in one step.

## Where things are

| What | Where | Status |
| --- | --- | --- |
| Design record: golden rules, decisions with reasons, rejected options, plan | [RFC-0004](../design/0004-flow-runner-and-stage-model.md) | Draft |
| **Scenarios** (the whole picture, start here) | [scenarios.md](scenarios.md) | For review |
| **Proposed ADRs** (step 1, for review) | [adr/](adr/README.md) | Proposed |
| YAML schemas and an example suite | [schemas/](schemas/README.md) | Built, matches the loader |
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

## Open for review

1. **Retries and snapshots, the `Environment` contract, phase 2:** built; see ADR-0017 and ADR-0022 and the code in `src/agenttrial/flow/` and `src/agenttrial/flowio/`.
2. **INV-05** is rewritten in ADR-0021, and the frozen compatibility corpus needs your hands. Both are deliberate edits of a protected area, listed in [decisions-for-review.md](decisions-for-review.md) under the cutover.
3. **YAML:** PyYAML behind a strict loader (YAML 1.2 core scalars, no duplicate keys, no anchors); see [decisions-for-review.md](decisions-for-review.md).

## Schemas and example (step 2)

See [schemas/README.md](schemas/README.md). Review after the ADRs are agreed.

## What is built

Code: `src/agenttrial/flow/` (standard library only: compile, plan, preflight, blind runner, loops, snapshots, state, resume, scrubbing) and `src/agenttrial/flowio/` (YAML loader, container environment, experiments on disk, fork, report, `migrate-suite`, command line). Tests: `tests/flow/`, `tests/flowio/`. Governance tests (imports, layers, size, the blind runner, every check code declared, raised and tested) are in `tests/flow/test_flow_architecture.py` and `tests/flowio/test_flowio_architecture.py`.

Not built: replacing the `agenttrial` command and removing the old engine (the cutover), and parity tests for the blueprint's stage programs (they are proven by the real runs in [proof-runs.md](proof-runs.md)).
