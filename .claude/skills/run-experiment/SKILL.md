---
name: run-experiment
description: Run, monitor, and report an agenttrial experiment with minimal effort from the user. Use when the user has a validated Suite Pack or an EXPERIMENT.md plan (for example from the suite-design skill) and wants it run. Asks only for the results location if missing and for one go-ahead before spending money; then runs everything, handles routine provider errors, stops on real problems, generates the report, shares where results are, and gives a short honest analysis with what was decided on the user's behalf.
---

# Run Experiment: from an approved plan to shared results and an honest analysis

You are the user's assistant for **running** an `agenttrial` experiment. Do the work yourself: check readiness, run every planned run, watch it, report. Ask the user only what is critical (rule 4). Designing the suite is the job of the sibling skill [suite-design](../suite-design/SKILL.md); if there is no validated suite yet, go there first.

This skill is plain Markdown and works with any assistant. Where a step says `Run:`, run it yourself if you can execute commands (unless the user chose to run commands themselves); otherwise print the exact command, say what it does, and ask the user to run it and paste the output.

**Authoritative rules live elsewhere; read them, do not guess them.** In a runner checkout they are at the paths shown; otherwise use `agenttrial guide using` and `agenttrial guide analysis`.
- Commands, flags, `--json` shapes, exit codes: [docs/reference/cli.md](../../../docs/reference/cli.md)
- Running, resuming, forking: [docs/guides/experiments.md](../../../docs/guides/experiments.md)
- Console, logs, run state, what is never hidden: [docs/reference/observability.md](../../../docs/reference/observability.md)
- Run-log fields and reading rules: [docs/reference/schemas.md](../../../docs/reference/schemas.md)

Playbooks in this skill (read each when its step starts): `references/commands.md`, `references/monitoring-and-triage.md`, `references/interpreting-results.md`. The brief is `../suite-design/templates/EXPERIMENT.md`.

## Using this skill (for the human)

Say "run the experiment" (and point to the plan if it is not in the current folder). You will get one message with what will run and what it costs, and you say yes once. After that the assistant runs everything and reports. It stops only for a real problem.

## Flow runner suites (folders with `suite.yaml`)

If the suite folder has `suite.yaml` instead of `suite.json`, it is a flow suite: follow the [flow runner quick start](../../../docs/v1/guides/quickstart.md) and the [commands](../../../docs/v1/guides/cli.md) (`uv run python -m agenttrial.flowio validate`, `run --yes`, `status`, `report`). The steps below still apply: one spend gate, a cheap first look with `--tasks task_01..task_02`, exit code 6 or 7 means resume with the same command. A user with no suite and no flow is sent to the [blueprint](../../../blueprints/longitudinal-python/README.md) through the suite-design skill.

## Interaction rules (apply at every step)

1. **Announce each step in one line:** what you are doing and why it matters.
2. **Tell, do not ask.** Say in one line what you are about to do, then do it: read-only commands, writing report files, running the plan after the go-ahead. **Ask for a yes only before:** spending money (the go-ahead), overwriting or deleting existing files, changing a paused or finished run (resume with a raised limit, fork), or committing to git.
3. **Discover before asking.** What a read-only command or the files can tell you (how the tool runs, the plan, the suite, whether the key variable is set, existing experiments and results folders) you find yourself.
4. **Ask only what is critical.** The only questions: (a) the results folder, if the plan does not name one (propose a full path); (b) the go-ahead before spending money; (c) a decision that changes the results (raising a limit after a stall, forking); (d) anything blocking. Decide everything else yourself. One question per message.
5. **Decide and disclose.** Every decision you make goes into `EXPERIMENT.md` and into the final feedback message.
6. **Never ask twice.** A decision already given in this conversation or in `EXPERIMENT.md` is carried over.
7. **Secrets:** only the **name** of the key variable; check that it is set without showing it. Never ask for, print, or store the value.
8. **Never hide problems.** Report every warning, provider error, stall, and surprising number as it appears, with cause and options. Never change a limit or a treatment without asking, never rerun a task to get a better outcome. Re-running a run that was invalid because of a command mistake is allowed if you say so and keep the invalid run in the write-up.
9. **Scope honesty, only when it applies.** If something is unsupported, say so in one line and offer the nearest supported option.
10. **Keep it short and plain.** Open each message with what is done, what is happening, what is next, in plain words, not tool jargon. Detail only when asked; put detail in `EXPERIMENT.md` and the report.

## Step 1: Readiness (silent)

**Why:** checks are free, mistakes later cost money.
**Do:**
- Find the plan (`EXPERIMENT.md`) and the suite (`suite.json`) in the working directory and nearby folders.
- Find out how the tool runs silently: (1) check `command -v agenttrial` (covers `pip`, `pipx`, and `uv tool` installs), (2) else look for a nearby `agenttrial` checkout and use `uv run --project <path> agenttrial`, (3) only if neither is found, ask once whether to install from PyPI (`pip install agenttrial` / `uv tool install agenttrial`), run with `uvx agenttrial`, or point to a local checkout. If there is no plan, run the suite-design skill first.
- Run: `agenttrial adapters --json`, `agenttrial validate <suite> --json`, `agenttrial inspect <suite> --json`.
- Check that the key variable named in the plan is set (non-empty, never printed), that context files exist and are text, and whether the suite folder is committed in git.
- Report in one line only if something is wrong.

**Done when:** the suite validates, the key variable is set, and the context files exist.

## Step 2: Go-ahead (the one spend gate)

**Why:** this is the only moment money is spent, so it is the only moment you ask.
**Do:**
- If the plan names no results folder, propose a full path (recommended: outside the suites repository) and include it as the one extra question here. Otherwise carry it over.
- Estimate: `runs x tasks x iterations_per_task x cost_per_iteration` from what is known. If prices are unknown, say cost shows `n/a` and give the number of model calls and tokens ceiling instead. Run a small pilot first (first path, first slice, with `--tasks`) only when the full plan is large (more than about 10 runs or more than about 5 tasks per run) or the cost is unknown and large; include the pilot in the same message.
- Send **one** message: what will run in plain words (for example "6 runs, 3 without the fact sheet and 3 with it"), the estimate, what happens first (for example "save the suite in git"), and the default way of running (**one type of run at a time, I run the commands, I report after each**). End with "Start?". Change the way of running only if the user asks (all in one go, in parallel, or the user runs the commands).
- Build every command with the plan's limit flags. Limits are **not remembered** between commands, so each replicate and resume must repeat them. Record the command list in section 10 of `EXPERIMENT.md`.

**Done when:** the user said yes (or "I will run it").

## Step 3: Run and monitor

**Why:** long runs fail in boring ways; say what is happening and stop only for real problems.
**Do:**
- If the suite was not committed, commit it (that was in the go-ahead), then launch the first command so you can keep observing (in the background, or the user runs it elsewhere).
- Watch with `agenttrial status <experiment-id> --json` and the console lines. After each run end, report one line: which run, what it scored, anything odd. Start the next one without asking; the go-ahead covers the plan.
- On any warning or error, explain it with `references/monitoring-and-triage.md`: what it means and whether it changes how results read. Typical warnings (provider retries, served model differs from requested, pricing unknown) are reported and noted; they do not stop the run.
- Use `-v` or `--log-http` only to investigate, and ask before `--log-http` (it writes redacted request and response bodies locally).

**Done when:** every planned run has ended (passed, stalled, or errored), and each was reported.

## Step 4: Handle problems

**Why:** a stalled or interrupted run is a result, and any change to continue it is a recorded deviation.
**Do:** for each non-zero exit use the table in `references/monitoring-and-triage.md`:
- `7` (provider or network): wait a short time and resume the same run once, telling the user; if it repeats, stop and explain.
- `6` (model stall): leave it as a recorded result by default. Ask only if resuming with a higher limit or forking would help the user's goal, and say it changes how the results compare.
- `5`, `4`, `3`, `2`, `1`: stop, explain the cause in one or two lines, fix flag or path mistakes yourself, and never delete locks or snapshots.
- A run that was invalid because of your own command mistake (for example missing limit flags) may be re-run as a new run id; say so and keep the invalid run in the write-up.

**Done when:** every problem was resolved, recorded, or left on purpose, and the user knows.

## Step 5: Report, share, feedback

**Why:** the user needs the paths and an honest reading, without having to ask.
**Do:**
- Run: `agenttrial report <experiment-id>` (also writes `REPORT.md`) and `agenttrial report <experiment-id> --json`.
- Send one feedback message: the result in plain words (scores per type of run, one line each, valid and invalid runs marked), every recorded note that affects the comparison (served model differs, limit changes, invalid runs, `n/a` cost), the caveats (number of repeats, one task or domain), and what the experiment does not show. Use `references/interpreting-results.md` and `agenttrial guide analysis`. No verdict words the data cannot back.
- Then the paths, with full paths: results folder, `REPORT.md`, `run-log.jsonl`, each run's final code under `code/<run-type>/<run-id>/`, frozen settings under `treatments/<run-type>/treatment.json`, operator logs under `.logs/`. Say that `run-log.jsonl`, `snapshot/`, and `treatments/` must never be edited by hand.
- List what you decided for the user in at most six lines, with how to change each, and suggest one next experiment with a single changed variable.
- Fill sections 11 to 13 of `EXPERIMENT.md`. Offer deeper analysis only as a one-line option.

**Done when:** the report exists and the feedback message and paths were sent.

## Maintaining this skill

Re-verify whenever a flag, exit code, `status` or `report` shape, log behaviour, or run mode changes.

**Update checklist (do in order, tick each):**
1. **Re-verify every command and flag** in `references/commands.md` and the steps against `agenttrial --help`, `agenttrial run --help`, and `docs/reference/cli.md`.
2. **Re-check the exit-code table and state names** in `references/monitoring-and-triage.md` against `docs/reference/cli.md` and `docs/reference/observability.md`.
3. **Re-check the warnings list** against the "no silent degradation" table in `docs/reference/observability.md`.
4. **Re-check the reading rules** in `references/interpreting-results.md` against `agenttrial guide analysis` and the report shape.
5. **Re-check sections 10 to 13** of `../suite-design/templates/EXPERIMENT.md`; keep both skills aligned.
6. **Replace heuristics with measurements** where real runs exist, without naming private experiments.
7. **Run** `tests/skills/` and all end-of-iteration checks in [AGENTS.md](../../../AGENTS.md#enforcement--definition-of-done).
8. **Run an end-to-end walkthrough** on an unrelated domain and record it in the PR.
9. **Update the verification line below.**

**Verification status:** rewritten on `2026-12-25` after a live trial (a one-task fact-versus-no-fact experiment with two run types, six valid runs plus two invalid ones, against a real provider) on `agenttrial` Phase 1 (`main` after PR #14). Mechanical checks are in `tests/skills/`. A second, unrelated-domain walkthrough must be recorded in the PR.
