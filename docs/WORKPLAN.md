# WORKPLAN: architecture refactors after the v0.6.1 hardening (temporary)

> **IMPORTANT: NEVER WAIT. This rule overrides everything else in this file except Step 0 (dependency check, below) and the Forbidden list in A3 (never merge, never push to main, no tags or releases, no corpus edits, no weakened tests, no real model calls beyond the A5b smoke runs).**

## How to start (for the remote agent receiving this file)

1. If the repo is not on this machine yet: `git clone https://github.com/hamednourhani/agenttrial.git`
   and `cd agenttrial`. Then `git fetch origin && git checkout plan/refactor-workplan`.
2. This file is `docs/WORKPLAN.md` on branch `plan/refactor-workplan`, next to `docs/roadmap.md`.
   It is tracked **temporarily**: the draft PR "[DO NOT MERGE] Refactor workplan" holds it, every
   task branch stacks on top of it, and the user removes it before merging (see A7). Do not edit it
   and do not delete it; if the plan changes, say so in a Progress log comment.
3. Do Step 0 below while the user is still here. Then work through Part A and Part B,
   writing the Progress log (Part D) as you go.


## The one rule above all: never wait

Never wait for the user, at any point, until every task is finished. Do not ask questions, do not
pause for review, do not wait for a merge. The user reviews the PRs one by one in the morning and
merges the ones they agree with. Time spent waiting is time lost.

- Something ambiguous or unclear? Choose the option that works and best serves extensibility,
  implement it, and list it in the PR under **"Open questions for the user"** with the choice made
  and the alternative. Then keep going.
- Push every PR (stacked, never merged) and move straight to the next step.
- Even a partial or imperfect result goes into a PR so it can be discussed; a working result is
  always better than a waiting session.

---

## STEP 0, before anything else: check every dependency on this machine

Do this the moment you start (skim the file once first so you know what the tasks need), while the user is still at the keyboard.
This is the **only** point where you may stop and wait for the user: if a dependency is missing
and you cannot install it yourself, say exactly what is missing and how to install it, and wait.
Once Step 0 passes, the never-wait rule above applies with no exceptions.

The second language for T5 is **Go**. No fallback to another language.

Check each item, and install what is missing yourself when you can (no sudo needed for Go):

| Dependency | Check | If missing |
| --- | --- | --- |
| git | `git --version` | ask the user |
| Python 3.11+ | `python3 --version` | ask the user |
| uv | `uv --version`, then `uv sync` | install with the official uv installer into the user's home |
| Project checks | `scripts/check.sh` exits 0 on `origin/main` | fix the environment, not the code |
| GitHub CLI | `gh --version`, `gh auth status` (logged in, push rights to the repo) | ask the user to run `gh auth login` |
| Push works | push a throwaway branch, then delete it on the remote | ask the user |
| **Go 1.22 or newer** | `go version` | download the official Linux tarball from go.dev/dl into `$HOME/.local/go`, add `$HOME/.local/go/bin` to `PATH` in the shell profile, re-check |
| Go works offline | in a temp dir: `go mod init probe`, a tiny `_test.go` using only the standard library, `GOTOOLCHAIN=local GOFLAGS=-mod=mod go test -json ./...` passes | fix `GOCACHE`/`GOPATH` permissions; set `GOTOOLCHAIN=local` so Go never tries to download a toolchain at night |
| Go visible to subprocesses | `uv run python -c "import shutil; print(shutil.which('go'))"` prints a path | fix `PATH` so the test run (and `scripts/check.sh`) can find `go` |

**Real-model access (also Step 0).** The end-of-task real run (A5b) uses DeepSeek through
`direct_api`, model `deepseek-flash`. Check, without ever printing the key:
- the API key env var is set (usually `DEEPSEEK_API_KEY`; find the name with
  `env | cut -d= -f1 | grep -i deepseek`) and its name, base URL, and model id are recorded;
- the live DeepSeek prices per 1M tokens (input uncached, input cached, output). Check the
  provider's pricing page; if you cannot, ask the user now. Record them; pass them with
  `--price-input-uncached`, `--price-input-cached`, `--price-output` on every real run.

**Baseline smoke runs on the current version (`origin/main`, v0.6.1), before any change:**
1. Stub smoke (A5b, offline) must pass.
2. Real smoke (A5b, one task, DeepSeek) must finish with the agent calling the model and the
   report generated. If it fails because of the key, network, or pricing, fix it now with the
   user. This proves the real run works **before** any refactor, so a later failure means the
   refactor broke something.

Write the results (versions, paths, key env var **name** only, prices, baseline smoke results)
as the first entry of the Progress log (Part D). Then continue with Part A.

---

Temporary file. Not part of the product. It is removed before the stack is merged.
The hygiene and docs-integrity tests scan it like any other doc, so it stays ASCII-only
(no long dashes) and free of private names, paths, and secrets.

This file is written for a Claude Code session that runs **unattended overnight** on a VM.
Read all of Part A before doing anything. Part B gives the order and intent of the
tasks; Part A3b says how to approach each one.

---

## Part A: How to run this unattended

### A1. Goal

Make `agenttrial` easier to extend (new agents, new model settings, new languages) without
growing core. The hardening pass (v0.6.1) built the safety net: acceptance tests
(`tests/acceptance/`), wiring tests (`tests/wiring/`), the compatibility corpus of every release
(`tests/compat/`), the canary out-of-tree adapter (`tests/canary/`), and architecture ratchets
(`tests/architecture/`). Every refactor below must keep that net green. The tag `v0.6.1` is the
"before" baseline.

Background reading, in this order: `AGENTS.md`, `docs/design/0003-agent-context-and-governance.md`
(sections 2 and 7), `docs/design/0002-capability-roadmap.md` (sections 4, 5, 7),
`docs/design/0001-testing-strategy.md` (section 7), `docs/architecture.md`,
`docs/reference/contracts.md`, `docs/reference/schemas.md`, `tests/architecture/baseline.json`.

### A2. Preflight (do this FIRST, while the user is still at the keyboard)

The user will leave after preflight. Anything that needs the user must be settled now.
Do not start task work until every item below is checked. There is no "go" from the user; start T1 as soon as the checks pass.

1. **Read this whole file**, then list every kind of command you expect to run for all tasks
   (uv, scripts/check.sh, pytest, ruff, pyright, lint-imports, git branch/commit/push of
   feature branches, gh pr create/view/edit/comment, the go toolchain for T5).
2. **Permissions.** Confirm the session will not prompt. Either the user started Claude Code with
   `--permission-mode bypassPermissions` on this VM, or `.claude/settings.local.json` allows all
   commands above. In both cases these **deny** rules must be present in
   `.claude/settings.local.json` (deny wins over allow and over bypass mode):
   ```json
   {
     "permissions": {
       "deny": [
         "Bash(gh pr merge:*)",
         "Bash(gh release:*)",
         "Bash(git push origin main:*)",
         "Bash(git push --tags:*)",
         "Bash(git push origin v*:*)",
         "Bash(git tag:*)",
         "Bash(git push --force:*)",
         "Bash(git push -f:*)"
       ]
     }
   }
   ```
   Test that the deny works: run `gh pr merge --help`; it must be refused by the harness.
   (Use `git push --force-with-lease` only on your own feature branches, never on `main`.)
3. **Tooling.** `uv sync` works; `scripts/check.sh` exits 0 on `main`; `gh auth status` is
   logged in with push rights; `git push` of a throwaway branch works (push, then delete it).
   Go and every other dependency were already checked in Step 0; re-check only `go version`.
4. **If anything above is missing, say so once** (the user may still be at the keyboard), work
   around it where you can, and start T1 without waiting for a reply. There is no approval step and no "go": the rules in A3 and the cycle in A3b
   are how you decide things from here on.
5. Recommended way to keep the session alive: start the work with `/loop` (no interval, self-paced)
   using the prompt `Continue docs/WORKPLAN.md from the Progress log comments on the workplan PR`, so a turn that ends early is
   picked up again. Each wake-up reads the Progress log comments (`gh pr view <workplan PR> --comments`) and continues from there.

### A3. Rules of the work (not a blanket approval)

Nothing here is pre-approved in bulk. Each change has to be justified by what you learned in the
check-learn-plan step of its task (A3b), and explained in its PR. The user reviews the PR stack in
the morning; that review is the approval.

What the tasks in Part B are expected to touch (when your plan shows it is needed):
- ADRs (next free number) and the ADR index. An ADR comes **before** the code that changes a
  `Protocol`, a contract dataclass, a schema, or an invariant, in the same stack.
- New schema versions with in-memory upcasters, and the matching snapshots
  (`tests/contracts/contract_surface.json`, `tests/schemas/schema_hashes.json`) in the same PR as
  the ADR-backed change.
- Lower values in `tests/architecture/baseline.json`, in the PR that improves them.
- For T5 only: new shipped Go adapters, their registration in `cli.py`, the `examples/minimal-go`
  suite, and `actions/setup-go` in the CI workflows (the user asked for Go support).
- Tests in `tests/canary/`, `tests/fakekit/`, and unit tests whose subject moved or changed on
  purpose. Name each such edit in the PR.

**Forbidden**, whatever the plan says:
- Merging any PR, pushing to `main`, creating or pushing tags, creating releases, bumping the
  package version in `pyproject.toml`.
- Editing or deleting anything under `tests/compat/corpus/` or `tests/compat/provider_corpus/`
  or `tests/compat/MANIFEST.json`. These are the drift detector.
- Weakening a test to make it pass: deleting assertions, adding `skip`, `xfail`, `noqa`,
  `type: ignore`, or raising a ratchet value in `baseline.json`. When a check fails, fix the code.
- Any real model call other than the real smoke runs defined in A5b (one task, `deepseek-flash`,
  within the spending cap). Everything else is offline.
- Committing anything private (INV-11), or editing or deleting `docs/WORKPLAN.md`.

### A3b. Every task: check, learn, plan, then build

The task descriptions in Part B are **starting hypotheses**, written before any refactor began.
The code will have changed by the time you reach later tasks. Never implement a task from its
description alone. For each task:

1. **Check.** Read the current code the task touches (as it is on top of the stack now, not on
   `main`), its tests, its docs, and the ADRs and RFC sections it cites. Run the relevant tests.
2. **Learn.** Write down, in the Progress log, how that part of the system actually works today:
   the call path, who owns which data, what the tests pin, and what the previous tasks changed.
   Note where the Part B description is wrong or out of date.
3. **Plan.** Write a short plan for the task in the Progress log: the PR steps, what each changes,
   which acceptance criteria apply, and which tests prove them. Adjust the acceptance criteria if
   what you learned shows they are wrong, and say why. Plan the **next** task's likely impact too,
   so problems show up early.
4. **Build and verify** per A5, one PR per planned step.
5. **Record what you learned** after the task (surprises, findings, things the next task must know)
   in the Progress log, then go back to step 1 for the next task.

### A4. If the old design cannot be kept

The user accepts a breaking change when it is the only reasonable way to improve extensibility.
Rules:
1. First try an in-memory upcaster. Breaking is a last resort; explain in the ADR why an upcaster
   cannot work.
2. Put the break in its own ADR and its own PR, with `BREAKING` in the PR title.
3. Old published data must never fail silently. If a corpus run can no longer be read, the code must
   refuse it with a clear, typed error that names the version and the last release that reads it,
   and you write a **new** test that asserts that error. Do not edit the corpus files; if an existing
   compat test must change, change only that test's expectation, and list every such test in the PR.
4. Add a `### Changed` entry marked **BREAKING** under `## [Unreleased]` in `CHANGELOG.md`, and say
   in the PR that a major version bump is needed. The user picks the version; never bump it yourself.

### A5. PR workflow: stacked, never merged

- Start from `plan/refactor-workplan` (it is `main` plus this file). Each task step gets its own branch, created from the
  **previous step's branch** (a stack), named `refactor/<task-id>-<short-name>`,
  for example `refactor/t1a-agent-config-adr`.
- Open each PR with `gh pr create --base <previous-branch>` (the first one with `--base plan/refactor-workplan`).
  The PR description must start with `Stacked on #<previous PR>` and end after the verification
  section (no "Generated with" line). Commit trailer: the `Co-Authored-By` line the session's own attribution
  reminder gives.
- Per PR, in order:
  1. Implement with tests (every behavior change gets a test).
  2. `scripts/check.sh` must exit 0. Paste the summary line (test count, time) in the PR.
  3. Run the gatekeeper (skill `gatekeep` or agent `gatekeeper`). Because the branch is stacked,
     tell it to review `git diff <previous-branch>...HEAD` (only this step), and use
     `origin/main...HEAD` only as context. Fix every finding that is not a nit. Re-run after any
     new commit, amend, or rebase (a hook blocks `gh pr create` until the pass matches HEAD).
  4. Pre-push scan of the diff for secrets, local paths, personal info.
  5. `git push -u origin <branch>`, then `gh pr create`.
  6. Write a Progress log entry (Part D). Move to the next step immediately.
- Never wait for review or merge. Never rebase a branch that already has an open PR unless the
  step below it changed; if you must, use `--force-with-lease` on that feature branch only.
- If a later step finds a bug in an earlier step, fix it in a new commit on the **current** branch
  (top of the stack) and note it in both PRs, instead of rewriting the lower branches.

### A5b. Smoke tests: stub on every PR, one real DeepSeek task after every finished task

The user always smoke-tests with the stub agent, and checks real behavior with one real task.
Keep every result; it is the evidence that nothing broke along the way.

Results live **outside the repo** in `$HOME/agenttrial-smoke-runs/` (never commit them; they are
local outputs). Use a new runs root per check, for example
`$HOME/agenttrial-smoke-runs/<step-id>-stub/` and `$HOME/agenttrial-smoke-runs/<task-id>-deepseek/`.

**Stub smoke (offline, free): on every PR that changes code**, before pushing:
```bash
uv run agenttrial validate examples/minimal-v1
uv run agenttrial run --runs-root "$ROOT" --suite examples/minimal-v1 \
  --experiment-id smoke-stub --arm baseline --agent stub \
  --stub-script examples/minimal-v1/stub_script.json
uv run agenttrial status --runs-root "$ROOT" smoke-stub
uv run agenttrial report --runs-root "$ROOT" smoke-stub
```
(Check the exact flags with `uv run agenttrial <command> --help`; they may change during T1/T2,
and if they do, the stub smoke must still work the same way for the user.)
Pass = exit 0, every task passed, report written, same outcome as the Step 0 baseline.

**Real smoke (paid, one task): once after each whole task finishes** (after T1c, T2b, T3, T4; T5 ends with the final run in T5e;
not after docs-only steps), on the top of the stack:
```text
# Template: replace every <...> with the Step 0 values before running.
uv run agenttrial run --runs-root "$ROOT" --suite examples/minimal-v1 --tasks <first task id> \
  --experiment-id smoke-deepseek --arm baseline --agent direct_api \
  --base-url <DeepSeek base URL from Step 0> --api-key-env <env var name from Step 0> \
  --model deepseek-flash --temperature 0 \
  --price-input-uncached <p1> --price-input-cached <p2> --price-output <p3>
uv run agenttrial report --runs-root "$ROOT" smoke-deepseek
```
- Suite: `examples/minimal-v1` (it has one task, `task_01`), unless the user names another suite
  at Step 0; then use that suite's first task. Use the same suite and task every time, so the
  results are comparable with the Step 0 baseline.
- Pass = the agent made real model calls, the run finished with a recorded outcome (a task that the
  model fails is a valid result, not a code bug), the report renders cost and served model, and no
  key or local path appears in the run folder (`grep -r` for the key value's first characters and
  for `$HOME` must find nothing).
- **Spending cap:** at most one real run per finished task, plus at most one retry after a provider
  error (HTTP 5xx, 429, network). Stop real runs for the night if the total reported cost passes
  **$2**. A provider outage is not a code bug: record it and continue the work (never wait).
- Record in the Progress log and in that task's last PR: outcome, iterations, tokens, cost, served
  model, wall time, and the comparison with the Step 0 baseline.

### A6. When something goes wrong (never stall)

- A check fails: debug and fix the code. Allow yourself about 3 serious attempts per problem.
- Still blocked after that: commit what you have, push, open the PR as a **draft** titled
  `[BLOCKED] ...` with a clear "What is blocked and why" section, log it in Part D, then:
  - move to the next task that does **not** depend on it (see the dependency graph in B0);
  - if every remaining task depends on it, stop task work and write the morning report.
- An ambiguous design choice is **not** a reason to stop. Use what you learned in A3b, pick the option that best serves
  extensibility and the invariants, record it in the PR under "Open questions for the user",
  and continue.
- Never loop on the same failure. Never start over from scratch on a branch that has a PR.

### A7. Morning report

When all tasks are done or blocked, post the "Morning report" as the last Progress log comment (Part D):
the PR stack in order (number, title, base, status: ready, draft, or blocked), the open questions
for the user (choices made without waiting), the breaking changes, what each acceptance criterion showed, a table of every stub and real smoke result against the Step 0 baseline, ratchet values
before and after, and what the user must do (merge order; after each squash merge, retarget the
next PR to `main` and rebase it with `git rebase --onto main <old-base-branch>`). The first
task PR is stacked on `plan/refactor-workplan`; merging it into `main` uses
`git rebase --onto main plan/refactor-workplan`, which drops this file, so it never reaches `main`.
Then close the workplan PR without merging.

---

## Part B: Tasks in priority order (the overnight scope)

Each task states its intent and starting acceptance criteria. They are hypotheses: refine them in
the A3b plan step from what the code shows at that point, and record every change and its reason.

### B0. Dependency order

```
T1a (ADR) -> T1b (treatment v5 + agent_config) -> T1c (cost moves to the agent adapter)
          -> T2a (engine stages, pure refactor) -> T2b (adapter names out of core)
          -> T3 (suite validation and assets out of core)
          -> T4 (typed adapter configs)
          -> T5 (Go as a supported second language, then the final run in Python and Go)
```
Why this order: T1 rewrites how the treatment is built inside `engine.py`; doing T2 first would
move that code twice. T2 gives T3 and T4 clear stage boundaries to plug into. T4 reuses the
adapter-owned schema pattern from T1 and touches the same configs as T3. T5 uses all of them and proves the result in a real run.
If T2a is blocked, T3 and T4 may still proceed on top of T1c (they do not strictly need the
stages); T2b needs T2a.

Global acceptance for **every** PR:
- `scripts/check.sh` exits 0 (ruff, pyright, import-linter, validate, pytest).
- The stub smoke (A5b) passes on code-changing PRs; the real smoke passes after each whole task.
- All tests in `tests/acceptance/`, `tests/wiring/`, `tests/compat/` pass with **no edits** to
  their assertions, unless A4 applies and the PR lists the changed tests.
- `tests/compat/` corpus files are untouched (`git diff --stat` shows nothing under it).
- No new `noqa`, `type: ignore`, `skip`, `xfail`.
- Ratchet values in `tests/architecture/baseline.json` are equal or lower; lowered in the same PR.
- Docs, `CHANGELOG.md` (`## [Unreleased]`), and `.claude/skills/` updated for user-visible changes (INV-13).
- Gatekeeper passed on the PR's head commit.

---

### T1. `agent_config` split (`treatment/v5`)  [RFC-0003 leak 1, RFC-0002 decision 8]

**Why.** Agent and vendor settings live in the core treatment contract. `TreatmentSpec`
(`src/agenttrial/contracts/types.py`) carries `provider`, `base_url_label`, `base_url_sha256`,
`base_url`, `api_key_env`, `model`, `temperature`, `reasoning_effort`, `prompt_template_version`,
`prompt_sha256`, `tool_set_version`, `tool_schema_sha256`, `stub_script_sha256`, and `pricing`
(`PricingSnapshot`, keyed by host and model). The treatment schema went v2 -> v3 -> v4 in one day
for an agent setting and a fork field. Every new model setting (prompt caching, tool profiles,
cache-write pricing for Wave 1) would bump a core schema again. After this split, only lifecycle
settings change the core treatment schema.

**Intent.**
- Core keeps identity only: experiment, arm, agent adapter name (and adapter config version),
  context blocks and skips, session mode, feedback formatter version, `max_response_tokens`
  (decide in the ADR whether it is core or agent config), metrics collectors, fork origin, description.
- Each agent adapter owns its settings in an opaque `agent_config` mapping, publishes a JSON
  `config_schema` and `config_version` through the `AdapterRegistry` (the registry already supports
  adapter-owned config schemas; reuse that). Core validates `agent_config` through the adapter,
  freezes it, and records its SHA-256. Core never reads keys inside it.
- Cost calculation moves into the agent adapter (it owns pricing). Core only sums the costs the
  adapter reports, and reports `n/a` when the adapter reports none (no silent degradation).
- Users see no change on the CLI: `--model`, `--base-url`, `--api-key-env`, pricing flags, etc.
  keep working; the composition root (`cli.py`) maps them into `agent_config`.

**T1a. ADR (docs only).** Write `docs/adr/00NN-adapter-owned-agent-config.md` covering: the
field-by-field split, the `agent_config` shape and hashing, who validates, how cost and pricing
move, the `treatment v4 -> v5` upcaster mapping (and the chain from v1), run-log impact (does
cost reporting change shape? prefer `extensions` or no change), and the CLI mapping. Update
`docs/adr/README.md`, point RFC-0002 decision 8 and RFC-0003 section 7 at it.
- Acceptance: doc-facts and docs-integrity tests pass; the ADR lists every field above with its new
  home; it names the tests that will enforce it (`Enforced by:`).

**T1b. Implement `treatment/v5` and `agent_config`.**
- New `src/agenttrial/schemas/treatment/v5.schema.json` (never edit v1 to v4), registry entry,
  upcaster v4 -> v5, `schema_hashes.json`, contract surface snapshot, `docs/reference/schemas.md`,
  `docs/reference/contracts.md`, `docs/adapters/direct_api.md` and `stub.md`.
- `direct_api` and `stub` read their settings from `agent_config` only.
- Acceptance:
  - `TreatmentSpec` no longer has the vendor fields listed above (grep proves it).
  - New experiments write `treatment/v5`; a test round-trips v5 and shows `agent_config` is
    validated by the adapter schema (a bad key fails before the agent runs, with a typed error).
  - All compat corpus tests (v0.1.0 to v0.6.0 treatments v1 to v4) pass unchanged, including
    status, report, in-place fork and cross-experiment fork.
  - A fork from a v4 corpus run into a new v5 experiment works.
  - Ratchet: core and contracts counts for `base_url`, `api_key`, `temperature`, `reasoning`,
    `provider` go down; `baseline.json` lowered in this PR.
  - The canary passes its own agent settings through `agent_config` with no core change (add a test).
  - Wiring tests (real executable, loopback `direct_api`) pass unchanged.

**T1c. Cost calculation into the agent adapter.**
- Acceptance: core has no pricing math; `PricingSnapshot` is owned by `direct_api` (or removed from
  contracts per the ADR); reports for every corpus tag still show the same costs as before
  (compare `agenttrial report` output for each `provider_corpus` tag against `main`; it must be
  byte-identical, or the diff explained in the PR); unknown pricing still reports `n/a`.

---

### T2. Engine stage refactor plus adapter names out of core  [RFC-0003 leaks 2 and 4]

**Why.** `ExperimentEngine.run` in `src/agenttrial/core/engine.py` is about 837 lines with
cyclomatic complexity about 104 (see `baseline.json`). Wave 1 features (cleanup/maintenance step,
pre-task hook, feedback modes, wording overlays) would otherwise go straight into it. Core also
knows adapter names: `"stub"` special cases (around engine.py lines 576 and 968), the
`workspace_adapter: str = "local_git"` default in `RunConfig`, `api_key` in `RunConfig`, and an
always-requested `"baseline_git"` metrics collector (around lines 430 and 540). The canary had to
register a fake `baseline_git` because of that.

**T2a. Explicit stages (pure refactor, no behavior change).**
- Split the run into named stages that match `docs/architecture.md` section 3 (setup/snapshot or
  fork, per-task loop: agent turn, smoke, gate, feedback, metrics, logging, finish). Use small stage
  functions or objects with a clear shared state, not a framework. Do not change outputs.
- Acceptance:
  - Zero changes to any test assertion; acceptance, wiring, compat, canary all pass.
  - `agenttrial report` output for every corpus tag is byte-identical to `main`.
  - `run` itself is short (target under about 100 lines); no function in `engine.py` over about
    150 lines; max complexity well under 104 (target under 25). Lower `baseline.json` to the new
    real values.
  - `docs/architecture.md` gets a short "stage -> code location" map (RFC-0003 section 3 item 7).

**T2b. Adapter names and defaults move to the composition root or to adapter capabilities.**
- `stub` special cases become an adapter capability or adapter-owned behavior; the default
  workspace adapter and always-on collectors are chosen in `cli.py`; `api_key` leaves `RunConfig`
  (pass secrets to the agent factory generically and keep registering them with the scrubber, INV-08).
- Acceptance:
  - `stub`, `local_git`, `baseline_git` counts in `core/` drop to 0 (or the ADR explains each one
    left); `baseline.json` lowered.
  - The canary (`tests/canary/tally.py`) no longer registers a `baseline_git` stand-in, and all
    canary tests pass.
  - Old treatments that list `baseline_git` in `metrics_collectors` still run and fork (corpus).
  - The secrets-through-every-channel privacy test still passes.
  - If a `Protocol` changes (for example a capability declaration), an ADR is in this PR or below it.

---

### T3. Suite validation and suite assets out of core  [RFC-0003 leak 3, RFC-0002 Pillar D]

**Why.** Core assumes Python. `core/validator.py` parses `hooks.py` with `ast.parse` (around line
104) and checks function names. `core/snapshot.py` (around line 192) and `core/validator.py`
(around line 463) know the gate's `scenarios_dir` key. A Go or TypeScript suite has no `hooks.py`
and may have other hidden assets.

**Intent.** Language- or gate-specific validation moves behind the gate or smoke adapter (for
example an optional `validate_suite(suite_dir, config) -> list[ValidationIssue]`). Adapters
declare which suite assets they need snapshotted and which are hidden from the agent (an asset
manifest), so core copies and hides what adapters declare instead of hardcoding `scenarios/` and
`hooks.py`. ADR first (Protocol change).

- Acceptance:
  - No `import ast` and no `hooks.py` literal in `core/`; no `scenarios_dir` key read by core.
  - `agenttrial validate examples/minimal-v1` and every example give the same issue codes as before
    (existing validator tests pass, moved to the adapter's tests where needed).
  - A non-Python suite (the canary's tally suite) validates through the same entry point with no
    Python assumption (new test).
  - Blind delivery holds: all INV-07 tests pass (scenario and hook files never reach the agent's
    workspace or prompt), including the feedback-turn tests.
  - Existing frozen snapshots in the corpus still verify and fork.
  - Ratchet values for core go down.

---

### T4. Typed adapter configs  [RFC-0003 leak 5]

**Why.** `SmokeCheck.check`, `Gate`, and `Metrics` take `config: Any`
(`src/agenttrial/contracts/protocols.py` around lines 50, 62, 74). Core passes raw dicts it does not
validate, so a typo in `suite.json` shows up only at run time.

**Intent.** Same pattern as T1: each smoke, gate, and metrics adapter publishes a config schema
and version; config is validated at `validate` time and before the agent runs; the adapter receives
a frozen, validated mapping (or its own typed object). ADR (Protocol change), can share the T3 ADR.

- Acceptance:
  - No `config: Any` in `contracts/protocols.py`.
  - A bad gate, smoke, or metrics config fails `agenttrial validate` and the run before any agent
    call, with a typed issue that names the adapter and the field (new tests, including one for the canary).
  - Every example suite and every corpus snapshot still validates and runs or forks.
  - `docs/adapters/*.md` document each adapter's config schema.

---

### T5. Go as a real, supported second language, then the final run in both languages  [RFC-0002 Pillar D]

**Why.** The canary proves the plug points with a made-up language whose gate is Python code run
in-process. It does not prove that a real toolchain works. The user's goal: **at the end of the
stack, run an experiment in Go exactly the way we run one in Python**, with the same CLI, and see
the real results of both in the morning. Whatever is needed for that must be implemented; it is
the last stage and the proof that the refactors made the system extensible.

**Intent.** Ship Go support in `src/`, like the Python adapters, wired in `cli.py`:
- **Adapters** (names and shape are your design; ADR first): a gate that runs the hidden scenarios
  against the workspace with `go test -json` (or a generic command gate configured for Go), a smoke
  check that runs `go build ./...` / `go vet`, and Go metrics if they are cheap (otherwise
  `baseline_git` only). Each publishes its config schema (T4 pattern), declares its suite assets
  and what is hidden from the agent (T3 pattern), and ignores build output in diff stats and export.
  Use `GOTOOLCHAIN=local`, standard library only, no network at run time.
- **Example suite** `examples/minimal-go/` mirroring `examples/minimal-v1/`: one or two small
  tasks, hidden scenarios, a `stub_script.json` that solves them, `AGENTS.md`, `standing_brief.md`.
  `agenttrial validate examples/minimal-go` passes.
- **Docs:** `docs/adapters/<name>.md` per new adapter, the adapter tables in `AGENTS.md` and
  `docs/` (the doc-facts test checks them), `docs/guides/suite-authoring.md` (a Go section),
  `CHANGELOG.md`, and `.claude/skills/suite-design` if it lists supported languages.
- **CI:** add `actions/setup-go` to `.github/workflows/ci.yml` and `release.yml` so the Go tests
  run in CI. Never `skip` a test because Go is missing.
- Anything in core that still blocks Go after T1 to T4 gets fixed here, in its own PR before the
  adapter PR, with an ADR if a `Protocol` or schema changes. Write each such fix down as a finding.
- The `agent` side needs no Go-specific code: `direct_api` and `stub` work for any language. If the
  agent prompt or tools assume Python, make them language-neutral (record a new prompt/tool version
  instead of editing the old one).

**PR steps (refine in A3b):** T5a ADR for the Go adapters; T5b any core fixes; T5c the adapters,
tests, and CI; T5d `examples/minimal-go` and docs; T5e the final run (below) and a docs PR that adds
the findings to RFC-0003 sections 2 and 7.

- Acceptance:
  - `agenttrial validate examples/minimal-go` passes; a broken Go suite gives typed issues.
  - Engine-level tests: a Go experiment runs end to end with the stub agent, including a gate failure
    that reaches the agent as feedback and gets fixed, a smoke failure that gets a fix turn, resume,
    and fork. Blind delivery and scrubbing hold (reuse the acceptance assertions): the Go scenario
    files never reach the agent's workspace or prompt.
  - Go build output does not show up in diff stats or exports.
  - All Python tests, the corpus, and the canary still pass; core ratchet values do not go up.
  - CI config installs Go; `scripts/check.sh` passes locally with Go present.

**T5e. The final run: both languages, same CLI, real results for the morning.**
On the top of the stack, after everything above is pushed, run in this order and keep everything
under `$HOME/agenttrial-smoke-runs/final/`:
1. Stub, Python: `examples/minimal-v1`, all tasks (A5b stub smoke).
2. Stub, Go: `examples/minimal-go`, all tasks, same command with the Go suite and its stub script.
3. Real, Python: one full task of `examples/minimal-v1` with `deepseek-flash` (A5b real smoke).
4. Real, Go: one full task of `examples/minimal-go` with `deepseek-flash`, identical flags except `--suite`.
5. `agenttrial status` and `agenttrial report` for each.

Pass = all four runs finish through the same `agenttrial run` command, both reports render, the
two stub runs pass every task, and the two real runs show real model calls with cost and served
model. A real task that the model does not pass is a valid result; report it honestly. Put a
side-by-side table (language, agent, outcome, iterations, tokens, cost, wall time, report path) in
the T5e PR and in the morning report. These two real runs count toward the $2 cap but are
**reserved**: if the cap is close, skip earlier optional retries, not these.

---

## Part C: Other work (NOT in the overnight scope unless the user says so)

Ordered by priority. Context is short on purpose; read the linked RFC section first.

1. **Wave 1 features** (RFC-0002 sections 4 and 7): maintenance/cleanup phase, feedback modes,
   pre-task hook, wording overlays, prompt caching and tool profiles. Blocked on T1 and T2, and on
   user decisions 1 to 7 in RFC-0002 section 7. One consolidated ADR, `treatment/v6` (or v5 if not
   yet released) plus `run-log/v3`.
2. **Compat corpus tag for the release that introduces v5.** Only at release time, by the user's
   release process (`tests/compat/README.md`).
3. **Governance polish** (RFC-0003 section 7): CI job requiring an ADR citation on PRs touching
   `contracts/` or `schemas/`; an ADR making the architecture checks binding; a later ADR note
   correcting ADR-0010's claim that INV-07 has no automated check.
4. **Test gaps** (RFC-0001 section 7): wheel `_resources` packaging test; exit codes 1, 6, 7 through
   the real executable; wiring tests are about 17s against a 5s target; Layer 2 re-audit; corpus
   lacks a run where a provider error ended a task, a crashed or resumed attempt, and a treatment
   with context files; `<TMP>`/`<WORKSPACE>` placeholder assertions (deliberately skipped so far).
5. **Contributor docs** (RFC-0003 sections 3 and 5): "add an adapter" guide and change recipes,
   numeric "small core" budgets, CLI and config deprecation policy, testing reference in
   `docs/reference/`, contributor skills (`add-adapter`, `change-schema`, `release`); adding skills
   needs the user's approval.
6. **CI maintenance:** GitHub Actions warn about Node.js 20 deprecation in three actions; bump them.
7. **Plugin discovery** via `importlib.metadata` entry points, only once an external adapter
   package exists (RFC-0002 Pillar D).
8. **Housekeeping:** corpus README rules (add a tag only when the saved format changes, never delete
   one); run the slow fork tests on one tag per format era to save time; delete the old local branch
   `feat/v2-schemas-mttr-attempts-arm-description` if the user agrees.

---

## Part D: Progress log

The Progress log lives as **comments on the draft PR "[DO NOT MERGE] Refactor workplan"**, not in
this file, so the stacked branches never change it. One comment per entry
(`gh pr comment <workplan PR> --body-file <file>`).

Format per entry: time, task step, branch, PR number, status (ready / draft / blocked), check.sh
summary, gatekeeper result, smoke results, open questions for the user, next step.

The first entry is the Step 0 result. The last entry is the Morning report (A7).
