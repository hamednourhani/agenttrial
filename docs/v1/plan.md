# Plan: from the skeleton to a v1 that runs every current suite

Status: working plan for the `next/v1` branch. Review file for open choices: [decisions-for-review.md](decisions-for-review.md).

## Goal and definition of done

One branch (`next/v1` here, `migrate/v1` in the suites repo) where:

1. Every suite we have today (`codebase-decay-b2b-retail-py`, `codebase-decay-b2b-retail-py-compact`, `karvian-facts`) is migrated and **runs on v1**: 1 to 3 real tasks each with the cheap model, plus full runs with the stub agent at no cost.
2. The v1 command line does what the 0.7.0 one does: `validate`, `inspect`, `run` (create, resume, fork), `status`, `report`, `migrate-suite`, with the same exit codes and similar `--json` shapes.
3. All tests pass (`scripts/check.sh` exits 0), including container tests that really run Docker. All documents are updated.
4. Nothing is merged, tagged or pushed to `main`. The old engine stays in the tree until you decide the cutover (see "Cutover").

## What we mirror from 0.7.0, and where it goes

| 0.7.0 part | v1 equivalent | Where |
| --- | --- | --- |
| `suite.json` + tasks, scenarios, hooks, brief | `suite.yaml` + `tasks/` + `files/` (data) + flow and stage files | migrated suites, `agenttrial migrate-suite` |
| Turn loop (agent, smoke, gate, feedback, max iterations, token cap) | loop group in the flow with a **deciding stage** and a `feedback/` folder (phase 2) | `src/agenttrial/flow/` |
| `direct_api` agent (6 file tools, prompt, pricing, retries) | a stage program in a **Docker image**, configured only by args and env | `blueprints/longitudinal-python/` |
| `python_callable` smoke, `python_subprocess` gate + hooks | two stage programs (in the checks image) | same blueprint |
| `baseline_git`, `python_ast` metrics | a metrics stage program (never gates) | same blueprint |
| `local_git` workspace + commit per passed task + reset on resume | runner snapshots (git outside the workspace), commit on pass, restore on resume | `flow/snapshot.py` |
| snapshot-first experiment, `provenance.json`, sha check | same idea, YAML files, frozen hash | `src/agenttrial/flowio/` |
| treatments per arm, frozen, `--context` blocks | Treatment v6: per-stage env/command/access changes, arm files | `flowio/` |
| locks, resume, fork, `.workspaces/`, `code/` export | same behavior in the new layout | `flowio/` |
| run log + `REPORT.md` (tokens, cost, MTTR, regressions) | records written by the runner, report built from them | `flowio/report.py` |
| scrubber, canaries | already in `flow/scrub.py` | done |
| CLI | new CLI over the same ideas | `flowio/cli.py` |
| schemas (JSON) | YAML schemas in `docs/v1/schemas` plus code checks | done, extended |

## New folders (nothing existing is edited except dependencies and docs indexes)

```
src/agenttrial/flow/          core: compile, plan, runner, snapshots, scrub (stdlib only)   [exists]
src/agenttrial/flowio/        files and people: YAML loader, experiment layout, locks, report, CLI (uses PyYAML)
blueprints/longitudinal-python/
  README.md                   what it is and how a suite uses it
  flows/ stages/ environments/   the files copied into a migrated suite
  programs/                      the code that runs inside the images (agent.py, smoke.py, gate.py, metrics.py)
docker/                       every Dockerfile we need, one folder per image, plus build.sh
  README.md                      what each image is for and how to build and check it
  agent/Dockerfile               direct_api agent stage
  checks/Dockerfile              smoke, gate and metrics stages
  build.sh                       builds all images from the programs folder and prints their digests
tests/flow/  tests/flowio/   (stage-program parity tests: open, see decisions)
docs/v1/                      ADRs, schemas, plan, decisions, guide
```

## Milestones (each ends with tests and a commit; order keeps a working slice early)

- **M0 Housekeeping**: PyYAML dependency (done), this plan, the decisions file.
- **M1 Loader**: strict YAML loader (no duplicate keys, no 1.1 booleans, no tags), folder to bundle, `validate` and `inspect` on any v1 suite folder. Tests: bad YAML cases, example suite, schema parity.
- **M2 Phase 2 in the core** (ADR-0022): deciding stage, loop group with `max_rounds`, feedback folder, task-token brake, stall versus pass per task, commit on pass, restore on resume. Tests for every row of the old turn-result table.
- **M3 Container environment** (ADR-0017 made real): Docker run with only the listed folders mounted, images built from `docker/`, network default none, `pass_env` by name, digest recorded in the frozen hash, preflight for the daemon and image. Tests run real containers.
- **M4 Blueprint programs and images**: port agent, smoke, gate (with hooks), metrics. Parity tests against the suites' reference implementations and the old gate rules.
- **M5 Experiment layer**: create from suite folder (snapshot, provenance, hash), arms and treatments, locks, resume, fork, code export, status, report.
- **M6 CLI**: commands, exit codes, `--json`. New commands were approved in this plan: `migrate-suite` and the v1 set above.
- **M7 Suite migration**: the three suites are **copied** with new names (`<suite>-v1`) on a new branch `migrate/v1` of the suites repo (local, push attempted only for the branch, never `main`). The existing suite folders are not touched, so 0.7.0 keeps working. Conformance tests carry over.
- **M8 Proof runs**: stub agent full runs for all three suites; real runs (karvian 1 task, compact 2 tasks, b2b 1 to 2 tasks) with the cheap model. Results stay outside every repo.
- **M9 Docs, skills and tests**: the user skills in `.claude/skills/` (`suite-design`, `run-experiment`) tell a user who has no defined flow, or does not know flows exist, to start from a blueprint (`blueprints/longitudinal-python` for now) and show the quickest path. Also: reference docs, guides, skills text, changelog, ADR index, `scripts/check.sh` green, gatekeeper review.

## Rules I keep while working alone

- Only the branches named above. No merge, no tag, no release, no push to `main`, no force push. No edits in `tests/compat/corpus`, `provider_corpus` or `MANIFEST.json`. No weakened tests, no `noqa`, `skip`, `xfail`, `type: ignore`.
- Spending: only the already approved cheap model through its existing key variable name, hard cap about $2 in total (about $0.25 already used), results outside the repos. The run stops itself at the cap.
- Anything unclear gets the choice I think is right and a line in `decisions-for-review.md` (what, why, how to undo) so we can review together.
- Nothing private in tracked files (paths, names, emails, secrets).

## Cutover (needs you, not done by me)

Replacing the `agenttrial` command and deleting the old engine touches the compatibility corpus and INV-05, which are yours. Until then both stacks live in one package and both test suites pass. The decisions file lists exactly what the cutover would remove.

## Honest risk

This is a multi-week scope done in one unattended stretch. The order above is chosen so the most valuable slice (one migrated suite running end to end in containers) exists first. The final report says exactly which milestones finished, which are partial, and why.
