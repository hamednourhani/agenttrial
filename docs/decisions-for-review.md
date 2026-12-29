# Decisions made without you (to review together)

Each entry says what was chosen, why, and how to undo it. This file is temporary: delete it when the review is done.

## Settled with you

1. **PyYAML** is the YAML library, behind a strict loader (`flowio/yamlio.py`). Accepted.
2. **No old and new side by side.** The cutover is done in this branch: the `agenttrial` command is the flow runner, and the 0.x engine, its adapters, its JSON schemas, its tests and its examples are removed. Accepted.
3. **A clean break from 0.x (option A).** The frozen 0.x compatibility corpus (`tests/compat/`) is deleted with the engine that read it. Experiments from 0.x are recognized, named and refused (exit 5, ADR-0021). Accepted.
4. **Commit trailers.** The 23 early commits carried a model trailer. The branch was rewritten locally and pushed under a new name (`next/v1-flow-runner`); the old branch was deleted by you. New commits have no trailer. Done.

## Choices I made for the cutover (review these)

5. **The blueprint carries its own code.** The 0.7.0 agent (direct API), smoke check, gate and metrics code moved into `blueprints/longitudinal-python/programs/lpy/`. The stage images no longer contain the `agenttrial` package; they install one pinned library each (`httpx` for the agent, `radon` for the checks). A stage program is independent of the runner. Undo: none needed; a second blueprint can copy the library or write its own.
6. **Public conversation API on the agent.** `DirectApiAgent` got `conversation()` and `continue_conversation()` so the agent program no longer reads private attributes to keep the chat between rounds. The saved chat is `agent-state/messages.json`.
7. **Smoke check is a stage in the loop.** A failing smoke check is reported to the agent in the next round together with the gate feedback, and it consumes a round. In 0.7.0 smoke retries did not consume an iteration. Why: keeps the core generic.
8. **Examples.** `examples/minimal` is the old `minimal-v1` carried over with `migrate-suite`, plus its stub script. **`minimal-go`, `minimal-java` and `minimal-typescript` were deleted** (they used the removed `command` adapters). Other languages return as blueprints (a checks image and three stage files); none is built. This loses the multi-language demo until then. Undo: restore them from 0.7.x and write the blueprints.
9. **Invariants rewritten (INV-01 to INV-13)** for the new layout, with named tests. INV-01 and INV-09 stay review-only (`tests/architecture/baseline.json`). The size and vendor-term ratchets of the old core are gone; the flow core has its own size and name tests.
10. **ADRs.** 0013 to 0022 are marked "Proposed (accepted when the 1.0 branch is merged)", so merging is what accepts them. 0001 to 0012 stay as history, with a note in the index where the 1.0 design replaces one. The "Enforced by" headers of 0010 to 0012 were updated (a header line, not the decision). RFCs 0001 to 0003 are kept as history.
11. **Schemas are frozen** by `tests/schemas/schema_hashes.json` from now on.
12. **CI** no longer installs Go, Java or Node. `CODEOWNERS` and the PR template follow the new paths.
13. **Version stays `0.7.0` in `pyproject.toml`.** The CHANGELOG has the `[Unreleased]` entry for 1.0.0. Bumping the version, `uv.lock` and tagging is the release step (yours).
14. **Not shipped in the wheel:** `blueprints/`, `docker/` and `examples/`. A `pip install agenttrial` user has the command but needs a repository clone for the blueprint, the Dockerfiles and the example. Open question: ship them as package resources, or publish the images.
15. **The suites repository (`migrate/v1`).** Three `-v1` copies of the suites, pushed as a branch (not `main`). Their conformance tests now use the blueprint's own library (set `AGENTTRIAL_BLUEPRINT_PROGRAMS`, or keep a sibling checkout named `agenttrial`).
16. **Skills** were rewritten for the new commands, the check codes and the blueprint. Their test checks every command and flag they mention against the real CLI, and that the template suite equals `examples/minimal`.

## Earlier choices (still stand)

17. **Stub agent still needs a key variable defined:** the CLI passes a dummy value for `--agent stub`.
18. **Churn is not in the report yet** (computable from the git snapshots).
19. **Not done from the Opus review:** a flow-agnostic treatment-flag layer (the flags assume the blueprint's `agent` and `gate` stage names, kept in `flowio/blueprint.py`); `--mount` instead of `-v` for paths with `:` or `,`; scrubbing of secrets shorter than 4 characters; Windows paths in the scrubber; the stub knob `smoke_fail_turns` does not work across rounds (one process per round).

## Still to review by you

ADRs 0013 to 0022 and the YAML schemas have not been read by you yet. Read the [scenarios](scenarios.md) first; they are the quickest way to see the whole design.
