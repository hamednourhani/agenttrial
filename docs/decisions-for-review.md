# Decisions made without you (to review together)

Each entry says what was chosen, why, and how to undo it. This file is temporary: delete it when the review is done.

## Settled with you

1. **PyYAML** is the YAML library, behind a strict loader (`flowio/yamlio.py`). Accepted.
2. **No old and new side by side.** The cutover is done in this branch: the `agenttrial` command is the flow runner, and the 0.x engine, its adapters, its JSON schemas, its tests and its examples are removed. Accepted.
3. **A clean break from 0.x (option A).** The frozen 0.x compatibility corpus (`tests/compat/`) is deleted with the engine that read it. Experiments from 0.x are recognized, named and refused (exit 5, ADR-0021). Accepted.
4. **Commit trailers.** The 23 early commits carried a model trailer. The branch was rewritten locally and pushed under a new name (`next/v1-flow-runner`); the old branch was deleted by you. New commits have no trailer. Done.

## Settled with you in the open-questions round

5. **Not packaged, not published.** Blueprints, `docker/` and examples stay out of the pip package, and no images are published until there is a real need. The documented practice is four steps: install, pick a blueprint (ours or your own), build its images, run. A missing image stops the run before it starts and the message says how to get it (`how_to_get` in the environment file). Accepted.
6. **The runner is blind to stages ([ADR-0023](adr/0023-the-runner-is-blind-to-stages.md)).** It knows no stage by name and there is no flag that changes a stage. Arms are treatment folders (`--treatment <folder>` or the suite's `treatments/<arm>/`); a key is a host variable a stage lists in its `run.pass_env`; the report is built from `record.jsonl`. Kept as flags because they are the runner's own mechanisms: `--max-rounds` (the loop) and `--tasks` (a slice). Accepted by you; how I read the details is in "My reading" below.
6b. **The runner reads a short list, nothing else (follow-up to 6, you asked for a mechanical guarantee).** A stage file has two parts: what the runner governs the flow with (`environment`, `timeout_seconds`, `retry`, `unenforced`) and an opaque `run` block (command, env, pass_env, network, limits) that only the stage's environment reads. A result's `details` and `usage` are free-form and never read by the runner. The runner has no token cap and no usage rule (the agent stage keeps its own `MAX_TASK_TOKENS`). The list is in `src/agenttrial/flow/contract.py`; `tests/flow/test_flow_blindness.py` fails on any key the core uses that is not on it, on any code that opens a `run` block, on a schema that differs from the list, and when renaming every stage changes the run. The stub environment moved from `src/` to `tests/`. The schemas are unreleased, so they were changed in place (no new version).
7. **Three more languages as blueprints.** TypeScript, Go and Java (Gradle), each with a minimal example. They share one stdlib-only checks program and reuse the Python blueprint's agent image. Each passed 2 of 2 tasks with the stub (real containers) and with a real model.

## My reading of your answers (tell me if wrong)

- **"Cannot override them by flag on the stages":** I removed every flag that sets a stage value, including a generic `--set`. If you meant a generic `--set stage.KEY=value` is fine, it is a small addition.
- **`--max-rounds` stays** (the loop). `--max-task-tokens` is gone: the runner has no token knowledge.
- **The stub arm takes no key.** A treatment changes a stage's `run` block by a deep merge, so the stub sets `pass_env: []`.
- **The task time limit stays in the flow** (`limits.task_timeout_seconds`): it is the runner's own clock and reads no result.
- **The agent stage's budget** moved into the stage: `MAX_TASK_TOKENS` in its `env`. When it is used up the round ends with a `fail` and no model call, and the loop runs out its rounds (0.x stopped the task with a brake).
- **The report lost its "regressions" column** (it was a gate-specific detail). The gate still writes `regression_ids` in its own `result.json`.
- **The 0.x suite converter moved** from a command to `blueprints/longitudinal-python/tools/migrate_0x_suite.py`.
- **`how_to_get` and `tmp_exec`** are new optional keys of a container environment (data, not flags). `tmp_exec` was needed so Go can run the binary it just built; the default stays hardened.
- **Image Dockerfiles moved** from `docker/` into each blueprint (`images/<image>/Dockerfile` and `tag`); `docker/build.sh <blueprint>` builds them.

## Choices I made for the cutover (review these)

8. **The blueprint carries its own code.** The 0.7.0 agent, smoke check, gate and metrics code live in `blueprints/longitudinal-python/programs/lpy/`; the images hold one pinned library each and not the `agenttrial` package.
9. **Public conversation API on the agent.** `DirectApiAgent` has `conversation()` and `continue_conversation()`; the saved chat is `agent-state/messages.json`.
10. **Smoke check is a stage in the loop and consumes a round** (in 0.7.0 it did not). Results of 1.0 and 0.x are not strictly comparable on rounds used. Stated in the CHANGELOG.
11. **Invariants INV-01 to INV-13 rewritten** for the new layout, with named tests; INV-03 now includes the blind rule.
12. **ADRs 0013 to 0023 are "Proposed"** until the 1.0 branch is merged. 0001 to 0012 stay as history.
13. **Schemas are frozen after the merge** by `tests/schemas/schema_hashes.json`. Until then they are unreleased and were edited in place (the snapshot is regenerated with each change).
14. **CI** no longer installs Go, Java or Node; `CODEOWNERS` and the PR template follow the new paths.
15. **Version stays `0.7.0` in `pyproject.toml`.** Bumping the version, `uv.lock` and tagging is the release step (yours).
16. **The suites repository (`migrate/v1`).** Three `-v1` copies, pushed as a branch (not `main`); their conformance tests use the blueprint's own library.
17. **Skills** were rewritten for the new commands and the arm folders; their test checks every command and flag against the real CLI.

- Secrets: the runner and the environments hold no secret values. A stage lists names in `run.pass_env`; a container gets `-e NAME`. One mandatory last step hides secrets in the whole run folder without knowing names (key shapes, bearer tokens, `NAME=value`, long random strings, long values of the runner's shell). It is best effort: a secret with no recognizable shape and not in the shell can get through. Workspace files are scanned and reported, not rewritten. Item 26 below is this change.

## Changes of the blind-runner follow-up that you have not reviewed

These came with item 6b. Tell me which you want changed.

22. **A used-up agent budget is a `fail`, not an `error`.** The round makes no model call and the loop runs out its rounds (exit 6). An `error` would stop the task at once but would be labeled an infrastructure error. The current limit is 20,000,000 tokens per task, as before; no run in this branch came near it.
23. **`RUN_INVALID` is a new preflight code.** Each environment checks its own `run` block (`check_run`). `PASS_ENV_UNSET` is gone: an unset secret variable is now a `REQUIREMENT` message from the environment. A bad key in a `run` block used to be `SHAPE`.
24. **The environment contract changed.** Six methods: `check_run`, `requirements(uses, host)`, `secrets`, `describe`, `capabilities`, `run`. The call carries `run`, `facts` (what the runner sets for every stage) and `host` (the host variables). Environments enforce only `read` and `write`; `network` is no longer a scope, so `unenforced` accepts `read` and `write` only.
25. **A treatment changes a stage only under `run`.** `env` and `command` as direct keys are gone; `run` is merged by deep merge (mappings merge, lists and text are replaced).
26. **Secrets: no one holds a value, and one last step hides them.** (Replaces the earlier "runner receives the whole host environment".) The stage call has no `host` field and an environment has no `secrets()` method. A container forwards names with `-e NAME`; the engine fetches the value. See the note above for the last step.
27. **The plan's "network" column became an environment-written cell** (a container writes `net:bridge` and the names it receives). New modules: `flow/contract.py` (the reviewed list), `flow/process.py` (shared reading of a process-style `run` block), `flowio/registry.py`.
28. **The stage record's `check` field holds only codes the runner wrote itself.** A stage's own `details` is never read. `usage` and `details` are free-form, and the result check only requires `usage` to be an object.
29. **The report has one column per `usage` key** that stages reported, instead of fixed in/out/cost columns.
30. **The agent image and the three `-v1` suites changed** (the agent keeps its own token count; stage files have the new shape). The images were rebuilt locally; nothing is published.

## Agreed in discussion (not code)

- Access is enforced by the environment's mounts (read-only for `read`, writable for `write`, nothing else present). The runner computes the lists, refuses an environment that cannot enforce them unless the stage says `unenforced`, and shows the plan. A third-party environment's claim is its author's responsibility. I dropped my ideas of a shared conformance test and a run-time probe. Not decided: whether to still write one short page of rules for environment authors.

## Still open

18. **Smoke consumes a round:** keep (recommended) or add an option so smoke retries are free as in 0.7.0.
19. **Small hardening:** `--mount` for paths containing `:` or `,`, scrubbing of very short secrets (both recommended before 1.0); Windows paths in the scrubber and the stub's `smoke_fail_turns` across rounds (document as limits).
20. **Churn in the report:** deferred (computable from the git snapshots).

## Questions to discuss later

21. **Where should blueprints live?** Entry 5 is accepted (blueprints are not in the pip package, by design, to keep the tool small). Idea from review: keep blueprints out of the tool repo, either inside the suites repo or in a separate blueprints repo. To discuss: what happens to the suites in that case, and what is the relation between a blueprint and a suite (a suite today copies a blueprint's flows, stages and environments; a test checks that the copy equals the blueprint)? Options to compare: (a) blueprints stay in the tool repo; (b) blueprints move into the suites repo, next to the suites that use them; (c) a separate blueprints repo that suites reference or copy from.
22b. **Report columns (item 29):** accepted for now, to be improved later (for example two spellings of one number give two columns, and the order is alphabetical).

## Still to review by you

ADRs 0013 to 0022 and the YAML schemas have not been read by you yet. Read the [scenarios](scenarios.md) first; they are the quickest way to see the whole design.

## After the release (post-release docs, not now)

31. **Mark the old suites and runs as frozen for 0.7.0.** In the suites repo, put a note in the README of every old suite and every old run folder: these work with `agenttrial` 0.7.0 only, they are frozen for reference, and they are a caution for readers. Versions 1.x use the refactored flow (suite, flow, stage, environment and treatment files); the old suites do not run on it.
    - **Why it matters:** anyone who already installed 0.7.0 keeps using it, so they must know which version their suite needs and when to upgrade.
    - **Migration is hard by hand.** Idea: prepare a skill that migrates a 0.x suite to v1 and links to it from those READMEs, and possibly creates a blueprint for the user. A starting point already exists (`tools/migrate_0x_suite.py` in the blueprint).
    - Do this once 1.0.0 is released; no change to the suites repo until then.

