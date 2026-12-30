---
name: gatekeep
description: Contributor gate for the agenttrial repository. Use before opening or updating a pull request, before a release, or when asked to check a change against the project rules. Reviews the current branch against the invariants in AGENTS.md (architecture boundaries, schemas and contracts, tests, docs, changelog, privacy) and records a pass for the current commit.
---

# Gatekeep: Review a Change Against the Project Rules

This skill does not restate the rules. The single source of truth is the **Invariants** section of the root `AGENTS.md`, plus the folder-level `AGENTS.md` files. Read them first, then apply them to the diff. If this file and `AGENTS.md` disagree, `AGENTS.md` wins and this file should be fixed.

Prefer running the review with a fresh context (a separate reviewer agent, or a new session) so the reviewer is not biased by having written the change.

## Step 1: Collect the change

```bash
git fetch origin main
git diff --stat origin/main...HEAD
git diff origin/main...HEAD
git status --short
```

Uncommitted changes are not part of the PR. Commit them or leave them out on purpose, and say which.

## Step 2: Run the deterministic gate

```bash
./scripts/check.sh
```

It must exit `0`. If it fails, stop: the verdict is FAIL and the fix is in the code, not in the check.

## Step 3: Review by changed area

Answer each question that applies. Cite the invariant ID for every finding.

| Changed path | Questions |
| --- | --- |
| `schemas/`, `tests/schemas/schema_hashes.json` | Is there an accepted ADR, and is it cited in the PR description (INV-05)? Was a released schema edited instead of adding a new version file? Is the snapshot updated in the same PR? |
| `src/agenttrial/flow/` | Does the diff add stage, adapter, vendor, container-engine or language names (INV-03)? Does it import anything but the standard library (INV-02)? Is the runner still blind (INV-04)? Is every new problem a declared check code with a test (INV-10)? Does a long function get longer without need? |
| `src/agenttrial/flowio/` | Does anything outside `yamlio.py` import PyYAML (INV-02)? Are engine names kept out of `flow/`? Is a partial write possible (use staging and an atomic rename)? Are access lists (INV-07), scrubbing (INV-08) and frozen arms (INV-06) intact? |
| `src/agenttrial/flowio/cli.py` | Are new commands or flags documented in `docs/reference/cli.md` and `README.md`, and used correctly in `.claude/skills/` commands (INV-13)? Does the exit-code table still match? |
| `blueprints/` (the dummy starter) | Do the stage programs stay independent of `agenttrial` (they run in images that have only their own libraries)? Are the library pins updated? Is the README (what you can change) still true? Was an end-to-end stub run done with rebuilt images? |
| `report` code (`flowio/report.py`) | Still unjudged: no averaging, labels, or hidden nulls (INV-09)? |
| `tests/` | Does every behavior change have a test? Were any checks, snapshots, or baselines edited, or `skip`, `xfail`, `noqa`, `type: ignore` added? Each needs an explicit justification in the PR. |
| `docs/`, `README.md`, `.claude/skills/` | Do the docs match the code after this change (versions, flags, layout, ADR index)? Are drafts kept in `docs/design/` and not presented as rules? |
| Any user-visible change | Is there an entry under `## [Unreleased]` in `CHANGELOG.md` (INV-13)? |
| Any runtime change | Was an offline end-to-end run done in addition to unit tests (`agenttrial build` then `run` with the starter, and a container blueprint from the catalog when containers are touched), and is it described in the PR? |
| Every file | Anything private: personal info, employer, private project or repo names, local paths, secrets (INV-11)? The hygiene test covers known patterns; still read the diff. |

For a **release**, also check: the version in `pyproject.toml` and `uv.lock` is bumped, `[Unreleased]` entries are moved under the new version, and the tag to be pushed matches the package version.

## Step 4: Verdict

Report in this shape:

```text
Gatekeep verdict: PASS | FAIL
Commit: <short sha>
Findings:
- [INV-xx] <file>: <what is wrong> -> <fix or where it belongs instead>
Not checked automatically (reviewed by hand): <list>
```

Each finding is either fixed before the PR or listed in the PR description with a reason. Never silently accept a finding.

## Step 5: Record the pass

Only on PASS, record the reviewed commit, so the local pre-PR hook lets the pull request through:

```bash
git rev-parse HEAD > "$(git rev-parse --git-dir)/gatekeep-pass"
```

Any new commit invalidates the pass; run the gatekeeper again.
