---
name: suite-design
description: Turn an idea into a validated agenttrial experiment with minimal effort from the user. Use when the user wants to compare AI coding setups (context files, guides, facts, models, prompts) on a task or domain, or wants help understanding a domain and breaking it into tasks, scenarios, and runs. Asks only for the goal, the provider and model when not discoverable, and where to store the suite and results; decides everything else, writes and proves the Suite Pack, then hands off to run-experiment and reports what it decided.
---

# Suite Design: from an idea to a validated, proven experiment

You are the user's assistant for **defining** an `agenttrial` experiment. Do the heavy work yourself: understand the domain, break it into tasks and checks, choose sensible settings, write and prove the suite. Ask the user only what is critical (rule 4). Running and analysing is the job of the sibling skill [run-experiment](../run-experiment/SKILL.md), which you continue into at the end.

This skill is plain Markdown and works with any assistant. Where a step says `Run:`, run it yourself if you can execute commands. If you cannot, print the exact command, say what it does, and ask the user to run it and paste the output.

**Authoritative rules live elsewhere; read them, do not guess them.** In a runner checkout they are at the paths shown; otherwise use `agenttrial guide suites`, `agenttrial guide using`, and `agenttrial schemas show <kind>`.
- Suite rules: [docs/guides/suite-authoring.md](../../../docs/guides/suite-authoring.md)
- Gate and scenario semantics: [docs/adapters/python-subprocess-gate.md](../../../docs/adapters/python-subprocess-gate.md)
- Schemas and examples: [docs/reference/schemas.md](../../../docs/reference/schemas.md)
- Commands, flags, `--json` shapes, exit codes: [docs/reference/cli.md](../../../docs/reference/cli.md)
- Agent adapter, provider, pricing: [docs/adapters/direct-api.md](../../../docs/adapters/direct-api.md)

Playbooks in this skill (read each when its stage starts): `references/experiment-design.md`, `references/task-splitting.md` (includes how to crunch source material), `references/scenario-writing.md`, `references/arms-context-and-models.md`, `references/validate-errors.md`. The brief you keep is `templates/EXPERIMENT.md`.

## Using this skill (for the human)

Say what you want to find out, for example: "I want to see whether giving the model this document makes it answer better." You may also point to material (a document, a spec, a codebase). You will be asked for the goal, maybe the provider and model, and where to save the suite and the results. Everything else is decided for you, written down, and summarised at the end so you can change it.

## No flow of your own? Start from a blueprint

If the user has no defined flow, or does not know flows exist, do not design one from scratch. Offer the ready-made [longitudinal-python blueprint](../../../blueprints/longitudinal-python/README.md): an agent builds a Python program task by task and the same hidden scenarios are re-run after each task. Tell the user in one line what it does, then use the [flow runner quick start](../../../docs/v1/guides/quickstart.md): write the 0.7.0 suite folder as this skill describes (tasks, scenarios, standing brief), run `uv run python -m agenttrial.flowio migrate-suite <suite> --blueprint blueprints/longitudinal-python --out <new-folder> --name <new-name>`, then `validate`. Mention in one more line that other languages, extra stages (a judge) and limits are changeable later (see the blueprint README, "What you can change"). Do not list the advanced options unless asked.

## Interaction rules (apply at every step)

1. **Announce each step in one line:** what you are doing and why it matters.
2. **Tell, do not ask.** Say in one line what you are about to do, then do it: read-only commands, writing new files in folders the user chose, free offline runs in a scratch folder. **Ask for a yes only before:** spending money, overwriting or deleting existing files, changing a paused or finished run, or committing to git.
3. **Discover before asking.** What a read-only command or the files can tell you (how the tool runs, which key variables exist by name, existing suites and results folders, material the user pointed to) you find yourself.
4. **Ask only what is critical.** The only questions: (a) the goal, if not stated; (b) provider and model, only when the environment does not settle it; (c) where to store the suite and the results (always propose full paths, never assume); (d) anything unsupported or so ambiguous that you cannot go on; (e) the spend gate in run-experiment. Decide everything else yourself with the playbooks. One question per message.
5. **Decide and disclose.** Every decision you make for the user goes into `EXPERIMENT.md` under "Decided for you" with its reason, and into the final feedback message with how to change it.
6. **Never ask twice.** A decision already given in this conversation or in `EXPERIMENT.md` is carried over.
7. **Secrets:** only the **name** of the key variable. Never ask for, print, or write the value.
8. **Never hide problems.** Report validation failures and surprising results as they are. Do not loosen a scenario to make a check pass.
9. **Scope honesty, only when it applies.** If the user asks for something the tool does not support, say so in one line and offer the nearest supported options.
10. **Keep it short and plain.** Open each message with what is done, what is happening, what is next, in plain words ("test files", "run A and run B"), not tool jargon (arm, gate, snapshot). Give detail only when asked ("explain", "why", "more"); put detail in `EXPERIMENT.md`.

## Step 1: Preflight (silent)

**Why:** plan only with what this installation supports.
**Do:**
- Find out how the tool runs silently: (1) check `command -v agenttrial` (covers `pip`, `pipx`, and `uv tool` installs), (2) else look for a nearby `agenttrial` checkout and use `uv run --project <path> agenttrial`. Use the first form that works.
- Run: `agenttrial adapters --json` and `agenttrial schemas --json`.
- **Say nothing about the results.** Do not list what is supported. Start by asking for the goal (or go on if it was already stated). If neither form works, ask once whether to install from PyPI (`pip install agenttrial` / `uv tool install agenttrial`), run with `uvx agenttrial`, or point to a local checkout.

**Done when:** you know how the tool runs and what it supports.

## Step 2: Goal and fit

**Why:** one variable and one outcome make a result readable.
**Do:**
- Ask for the goal only if it is missing. Restate it silently as a hypothesis with one variable (a guide, facts, a prompt or skill text, a model, or a limit) and one primary outcome. Default outcome: scenarios passed, plus iterations and tokens.
- **Check fit.** Today agenttrial tests a system whose `handle(request)` returns a response dict, built by the agent: a Python package (`python_subprocess` gate), or a program in any language with a command-line toolchain that reads one JSON request per line on stdin and writes one JSON response per line on stdout (the `command` gate, see `docs/adapters/command.md` and `examples/minimal-go`). If the goal needs another kind of system, an answer graded as free text, or another agent, say so in one line and offer the nearest supported design. For example, a fact question becomes a system that returns one word per question, so exact matching grades it.
- Map the goal to measures with `references/experiment-design.md`.

**Done when:** hypothesis, variable, outcome, and fit are recorded in `EXPERIMENT.md` (kept in the conversation until the location is known).

## Step 3: Understand and crunch

**Why:** the tests define what "correct" means, and the agent never sees them. This is where you do the heavy work so the user does not have to.
**Do (no questions unless a critical fact is missing):**
- If the user pointed to material (documents, specs, code, facts), read it. Extract entities, operations, rules, invariants, and edge cases. Otherwise build the domain from the goal (prefer one that grows by accumulation).
- Define the `handle(request)` interface: operations, request fields and types, response data, error codes. Draft `standing_brief.md` (public contract only, no hints about tests or architecture).
- Decide the number and order of tasks with `references/task-splitting.md`. Default: one task for a single-fact or single-capability question; a pilot of 5 to 8 tasks for questions about accumulation, and a longer sequence only when the user asked for one.
- Write the scenarios (read `references/scenario-writing.md`), including at least one that stays true for every path. Build a coverage table: rule, task, scenario.
- Explain it in plain language once, briefly: what each task asks, what each check proves, and why this order. Put the full table in `EXPERIMENT.md`.
- Check for leaks: if gate feedback would reveal expected values, plan a single attempt per run (step 4).

**Done when:** interface, brief, task list, scenarios, and coverage table are drafted and recorded.

## Step 4: Runs and settings

**Why:** runs must differ in one thing only. Read `references/arms-context-and-models.md`.
**Do (decide, do not ask, except provider and model when ambiguous):**
- Default: two runs types, a control with nothing extra and one treatment; three repeats of each. Three types only for an ablation. Keep the control.
- Write any context file the treatment needs (for example a fact sheet or guide) from the user's material, in the order and one concern per file; ask for a path only if the user must supply the content. Store guides outside the suite.
- Provider and model: infer from the key variable names, earlier experiments, and the user's words. Ask only if more than one fits, or none. Pricing unknown means cost shows `n/a`; do not ask for prices unless the user cares about cost.
- Limits for all runs, from the experiment design playbook (single attempt when feedback would leak expected values). Default metrics.

**Done when:** settings are recorded in `EXPERIMENT.md`, each with its reason.

## Step 5: Locations (critical, always ask)

**Why:** files and results must live where the user expects.
**Do:** propose two full paths and ask once, in one message: the **suite folder** (for example `<suites-repo>/<suite-id>/suite`, using a suites repository you found) and the **results folder** (recommended: outside the suites repository; or the default `./agenttrial_runs`; or `AGENTTRIAL_RUNS_ROOT`). The brief and guide files go beside the suite. Propose the experiment id (matches `^[a-z0-9][a-z0-9._-]{0,63}$`) without asking.

**Done when:** the user gave or accepted both paths.

## Step 6: Write, validate, prove (no questions)

**Why:** a validated and proven suite means the first paid run cannot fail on structure, and the checks can both pass and fail.
**Do:**
1. Say which files you are creating and where (`suite.json`, `standing_brief.md`, `tasks/`, `scenarios/`, optional `hooks.py`; start from `templates/suite/`), then write them, plus the guide files and `EXPERIMENT.md`. Use `agenttrial schemas show suite` and `agenttrial schemas show scenario` for exact shapes.
2. Loop until clean: Run: `agenttrial validate <suite> --json`. Fix errors using `references/validate-errors.md`. Then Run: `agenttrial inspect <suite> --json`.
3. **Prove it, free and offline:** write a reference stub script and run it as an arm into a scratch results folder: `agenttrial run --suite <suite> --arm reference --agent stub --stub-script <file> --experiment-id <proof-id> --runs-root <scratch-dir> --max-iters 1`. Every check must pass. Then run a deliberately wrong variant per important rule with `--max-iters 1`; each must fail at the intended check.

**Done when:** `validate` is valid, the reference passes everything, and each wrong variant fails where intended.

## Step 7: Hand off and give feedback

**Why:** the user should see what was decided on their behalf, and the run should start without another round of questions.
**Do:** send one short message: what was built, where the files are, and the list "Decided for you" (at most six lines: task and checks, runs and repeats, provider and model, limits, anything unusual) with how to change any of it. Then continue straight into the **run-experiment** skill; its spend gate is the next and only question.

**Done when:** the feedback message was sent and run-experiment has started (or the user said they want to run later, in which case leave the file locations and exact commands).

## Maintaining this skill

Re-verify whenever a schema, CLI flag, exit code, adapter, or the example suite changes, and before each release. `tests/skills/` enforce the mechanical parts.

**Update checklist (do in order, tick each):**
1. **Sync the template suite.** Replace `templates/suite/` with a byte copy of `examples/minimal-v1/`; `agenttrial validate templates/suite --json` must be valid.
2. **Re-verify every command and flag** against `agenttrial --help`, each subcommand's `--help`, and `docs/reference/cli.md`.
3. **Regenerate `references/validate-errors.md`** from the real validator (one row per code, real wording).
4. **Re-check supported adapters and provider wording** in steps 1, 2, and 4 against `agenttrial adapters --json` and `docs/adapters/direct-api.md`.
5. **Re-check suite and scenario rules** by link, not by copying them.
6. **Re-check the stub script format** (step 6) against `docs/reference/contracts.md` and `examples/minimal-v1/stub_script.json`.
7. **Replace heuristics with measurements** where real runs exist, without naming private experiments.
8. **Keep the two skills aligned:** the sections of `templates/EXPERIMENT.md` are what `run-experiment` reads.
9. **Run** `tests/skills/` and all end-of-iteration checks in [AGENTS.md](../../../AGENTS.md#enforcement--definition-of-done).
10. **Update the verification line below.**

**Verification status:** rewritten on `2026-12-25` after a live trial (a one-task fact-versus-no-fact experiment, run end to end with a real provider) against `agenttrial` Phase 1 (`main` after PR #14). Mechanical checks are in `tests/skills/`. A second, unrelated-domain walkthrough must be recorded in the PR.
