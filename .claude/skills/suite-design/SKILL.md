---
name: suite-design
description: Turn an idea into a validated agenttrial experiment with minimal effort from the user. Use when the user wants to compare AI coding setups (context files, guides, facts, models, prompts) on a task or domain, or wants help understanding a domain and breaking it into tasks, scenarios, and runs. Asks only for the goal, the provider and model when not discoverable, and where to store the suite and results; decides everything else, writes and proves the suite, then hands off to run-experiment and reports what it decided.
---

# Suite Design: from an idea to a validated, proven experiment

You are the user's assistant for **defining** an `agenttrial` experiment. Do the heavy work yourself: understand the domain, break it into tasks and checks, choose sensible settings, write and prove the suite. Ask the user only what is critical (rule 4). Running and analysing is the job of the sibling skill [run-experiment](../run-experiment/SKILL.md), which you continue into at the end.

This skill is plain Markdown and works with any assistant. Where a step says `Run:`, run it yourself if you can execute commands. If you cannot, print the exact command, say what it does, and ask the user to run it and paste the output.

**Authoritative rules live elsewhere; read them, do not guess them.**
- Suite rules, scenario rules, the `handle()` protocol: [docs/guides/suite-authoring.md](../../../docs/guides/suite-authoring.md)
- Commands, flags, exit codes: [docs/reference/cli.md](../../../docs/reference/cli.md)
- Check codes (what `validate` reports): [docs/reference/observability.md](../../../docs/reference/observability.md#5-check-codes)
- The blueprint (how a suite runs): [blueprints/starter/README.md](../../../blueprints/starter/README.md) is the dummy that ships with the tool; the real ones are in the `agenttrial-blueprints` catalog repository, each with its own README
- The YAML kinds: [schemas/README.md](../../../schemas/README.md)

Playbooks in this skill (read each when its stage starts): `references/experiment-design.md`, `references/task-splitting.md` (includes how to crunch source material), `references/scenario-writing.md`, `references/arms-context-and-models.md`, `references/validate-errors.md`. The brief you keep is `templates/EXPERIMENT.md`. The starting suite is `templates/suite/` (a copy of `examples/starter`, which runs on the dummy `blueprints/starter`).

## Using this skill (for the human)

Say what you want to find out, for example: "I want to see whether giving the model this document makes it answer better." You may also point to material (a document, a spec, a codebase). You will be asked for the goal, maybe the provider and model, and where to save the suite and the results. Everything else is decided for you, written down, and summarised at the end so you can change it.

## Just trying it? Start here (no interview)

If the user only wants to see how agenttrial works ("try it", "show me", "demo", or no goal at all), do not interview them. Say in one line what will happen, then do it: use the tool's own example, `examples/starter` with the dummy `blueprints/starter` (from the tool's repository; clone it if only the tool is installed). It needs no model, no Docker and no key and costs nothing. Build it and run the arm `stub` (it finishes) and the arm `wrong` (it stalls on purpose) into a scratch results folder, then show the report in plain words: what each task was, what the checks said, and what a stall looks like. Use `--yes`: the plan is the tool's own and runs only its own stub programs. Then ask one question: **"Do you accept this as the demo, do you want to know more, or do you want to create your own?"** "Know more" gets an explanation with the picture of the flow; "your own" continues with step 2 below. Ask nothing else before that.

## No flow of your own? Start from a blueprint

Stages that run a model or generated code belong in a `container` environment: the `host` environment enforces nothing, it only warns, and you propose a container instead.

If the user has no defined flow, or does not know flows exist, do not design one from scratch and do not ask them to choose. A suite holds only the content (tasks, hidden scenarios, brief, arms) and **names a blueprint**; the blueprint holds how it runs. Use the sibling skill [blueprint-design](../blueprint-design/SKILL.md): it picks the best existing blueprint for what the user wants, says what it picked and why with a picture of its flow, and asks one question: accept, know more, or create your own. It also adjusts a copy or creates a new one when the user asks. Record its answer in the Blueprint lines of `EXPERIMENT.md` (section 1) and start the suite from that blueprint's example suite in the catalog (`examples/<blueprint-name>`); read the blueprint's README for what a suite must supply (`needs` in its `blueprint.yaml`). The blueprint is built with `agenttrial build`, so there is no separate image script.

Do not list advanced options (extra stages, limits) unless the user asks; blueprint-design handles them when asked.

## Interaction rules (apply at every step)

1. **Announce each step in one line:** what you are doing and why it matters.
2. **Tell, do not ask.** Say in one line what you are about to do, then do it: read-only commands, writing new files in folders the user chose, free offline runs in a scratch folder. **Ask for a yes only before:** spending money, overwriting or deleting existing files, changing a paused or finished run, or committing to git.
3. **Discover before asking.** What a read-only command or the files can tell you (how the tool runs, which key variables exist by name, existing suites and results folders, material the user pointed to) you find yourself.
4. **Ask only what is critical.** The only questions: (a) the goal, if not stated; (b) provider and model, only when the environment does not settle it; (c) where to store the suite and the results (always propose full paths, never assume); (d) anything unsupported or so ambiguous that you cannot go on; (e) the spend gate in run-experiment. Decide everything else yourself with the playbooks. One question per message.
5. **Decide and disclose.** Every decision you make for the user goes into `EXPERIMENT.md` under "Decided for you" with its reason, and into the final feedback message with how to change it.
6. **Never ask twice.** A decision already given in this conversation or in `EXPERIMENT.md` is carried over. A user who only wants to see how it works is asked nothing until the one final choice (accept, know more, or create your own); never interview a user who did not ask for a design.
7. **Secrets:** only the **name** of the key variable. Never ask for, print, or write the value.
8. **Never hide problems.** Report validation failures and surprising results as they are. Do not loosen a scenario to make a check pass.
9. **Scope honesty, only when it applies.** If the user asks for something the tool does not support, say so in one line and offer the nearest supported options.
10. **Keep it short and plain.** Open each message with what is done, what is happening, what is next, in plain words ("test files", "run A and run B"), not tool jargon (arm, gate, snapshot). Give detail only when asked ("explain", "why", "more"); put detail in `EXPERIMENT.md`.

## Step 1: Preflight (silent)

**Why:** plan only with what this installation supports.
**Do:**
- Find out how the tool runs silently: (1) `command -v agenttrial`, (2) else look for a nearby `agenttrial` checkout and use `uv run --project <path> agenttrial`. The blueprints catalog (`agenttrial-blueprints`) is a separate repository: find a nearby checkout, or ask once where it is or whether to clone it. Use the first tool form that works; if none does, ask once where the checkout is or whether to clone it.
- Run: `agenttrial --version`, and `docker info` (Docker must be running for container suites). The stage images are built by `agenttrial build` (once per blueprint); say so when you first need them.
- **Say nothing about the results** unless something is missing. Start by asking for the goal (or go on if it was already stated).

**Done when:** you know how the tool runs, where the blueprints catalog is, and that Docker is available (or how to get it).

## Step 2: Goal and fit

**Why:** one variable and one outcome make a result readable.
**Do:**
- Ask for the goal only if it is missing. Restate it silently as a hypothesis with one variable (a guide, facts, a prompt or skill text, a model, or a limit) and one primary outcome. Default outcome: scenarios passed, plus tries and tokens.
- **Check fit.** The Python blueprint tests a system built by the agent: a Python package whose `create_system()` returns an object with `handle(request) -> dict`. If the goal needs another language, another kind of system, or an answer graded as free text, say so in one line and offer the nearest design. For example, a fact question becomes a system that returns one word per question, so exact matching grades it. Another language: blueprint-design picks the TypeScript, Go or Java blueprint from the catalog (same scenario files, JSON lines over stdin and stdout); any other language is a new blueprint (a checks image and the two settings `BUILD_COMMAND` and `RUN_COMMAND`, see the TypeScript blueprint as the smallest example), an advanced step to offer only if the user needs it.
- Map the goal to measures with `references/experiment-design.md`.

**Done when:** hypothesis, variable, outcome, and fit are recorded in `EXPERIMENT.md` (kept in the conversation until the location is known).

## Step 3: Understand and crunch

**Why:** the tests define what "correct" means, and the agent never sees them. This is where you do the heavy work so the user does not have to.
**Do (no questions unless a critical fact is missing):**
- If the user pointed to material (documents, specs, code, facts), read it. Extract entities, operations, rules, invariants, and edge cases. Otherwise build the domain from the goal (prefer one that grows by accumulation).
- Define the `handle(request)` interface: operations, request fields and types, response data, error codes. Draft `prompts/standing_brief.md` (public contract only, no hints about tests or architecture).
- Decide the number and order of tasks with `references/task-splitting.md`. Default: one task for a single-fact or single-capability question; a pilot of 5 to 8 tasks for questions about accumulation, and a longer sequence only when the user asked for one.
- Write the scenarios (read `references/scenario-writing.md`), including at least one that stays true for every path. Build a coverage table: rule, task, scenario.
- Explain it in plain language once, briefly: what each task asks, what each check proves, and why this order. Put the full table in `EXPERIMENT.md`.
- Check for leaks: if gate feedback would reveal expected values, plan one try per task (step 4).

**Done when:** interface, brief, task list, scenarios, and coverage table are drafted and recorded.

## Step 4: Runs and settings

**Why:** runs must differ in one thing only. Read `references/arms-context-and-models.md`.
**Do (decide, do not ask, except provider and model when ambiguous):**
- Default: two arms, a control with nothing extra and one treatment; three repeats of each. Three arms only for an ablation. Keep the control.
- Write one **arm folder** per arm (a `treatment.yaml` plus the files it brings; start from the blueprint's `treatment-templates/model/`), and any context file the treatment needs (for example a fact sheet or guide) from the user's material, one concern per file; ask for a path only if the user must supply the content. Store arm folders and guides outside the suite.
- Provider and model: infer from the key variable names, earlier experiments, and the user's words. Ask only if more than one fits, or none. Pricing unknown means cost shows `n/a`; do not ask for prices unless the user cares about cost.
- Limits for all runs, from the experiment design playbook (`--max-tries 1` when feedback would leak expected values).

**Done when:** settings are recorded in `EXPERIMENT.md`, each with its reason.

## Step 5: Locations (critical, always ask)

**Why:** files and results must live where the user expects.
**Do:** if the user is only trying it, use a scratch folder and do not ask. Otherwise propose two full paths and ask once, in one message: the **suite folder** (for example `<suites-repo>/<suite-id>`, using a suites repository you found) and the **results folder** (`--runs-root`; recommended: outside the suites repository). The brief and guide files go beside the suite. Propose the experiment id (letters, digits, `.`, `_`, `-`) without asking.

**Done when:** the user gave or accepted both paths.

## Step 6: Write, validate, prove (no questions)

**Why:** a validated and proven suite means the first paid run cannot fail on structure, and the checks can both pass and fail.
**Do:**
1. Say which files you are creating and where, then copy the chosen blueprint's example suite from the catalog (or `templates/suite/` for the dummy) to the suite folder and replace the tasks (`tasks/`), the list in `suite.yaml`, the brief (`prompts/standing_brief.md`) and the hidden scenarios (what the blueprint's `needs` lists, for example `files/checks/`). Settings of the system under test (for example `PACKAGE`, `TARGET`, `BUILD_COMMAND`) live in the blueprint's stage files: follow its conventions, or change them for an arm with `stages.<stage>.run.env` in the arm folder. Write the guide files and `EXPERIMENT.md`. Remove `treatments/stub/` (its script belongs to the example tasks).
2. Loop until clean: Run: `agenttrial validate <suite> --blueprint <blueprint-folder>`. Fix problems using `references/validate-errors.md`. Then Run: `agenttrial inspect <suite> --blueprint <blueprint-folder>` and confirm the stage that writes the code cannot read the checks folder.
3. **Prove it, free and offline:** write a reference stub script (format: the stub script of the blueprint's example suite, `treatments/stub/stub/script.json`), put it in an arm folder next to a copy of `templates/suite/treatments/stub/treatment.yaml` (name it `reference`), and build and run it into a scratch results folder: `agenttrial build --runs-root <scratch-dir> --experiment <proof-id> --suite <suite> --blueprint <blueprint-folder>`, then `agenttrial run --runs-root <scratch-dir> --experiment <proof-id> --arm reference --treatment <reference-arm-folder> --max-tries 1 --yes`. Every check must pass. Then run a deliberately wrong variant per important rule with `--max-tries 1`; each must fail at the intended check.

**Done when:** `validate` says valid, the reference passes everything, and each wrong variant fails where intended.

## Step 7: Hand off and give feedback

**Why:** the user should see what was decided on their behalf, and the run should start without another set of questions.
**Do:** send one short message: what was built, where the files are, and the list "Decided for you" (at most six lines: task and checks, runs and repeats, provider and model, limits, anything unusual) with how to change any of it. Then continue straight into the **run-experiment** skill; its spend gate is the next and only question.

**Done when:** the feedback message was sent and run-experiment has started (or the user said they want to run later, in which case leave the file locations and exact commands).

## Maintaining this skill

Re-verify whenever a schema, CLI flag, exit code, check code, the blueprint, or the example suite changes, and before each release. `tests/skills/` enforce the mechanical parts.

**Update checklist (do in order, tick each):**
1. **Sync the template suite.** `templates/suite/` is a copy of `examples/starter/` without its `README.md`; `agenttrial validate templates/suite --blueprint blueprints/starter` must say valid.
2. **Re-verify every command and flag** against `agenttrial --help`, each subcommand's `--help`, and `docs/reference/cli.md`.
3. **Regenerate `references/validate-errors.md`** from the check codes (one row per code).
4. **Re-check the fit statement** in step 2 against the blueprint README.
5. **Re-check suite and scenario rules** by link, not by copying them.
6. **Re-check the stub script format** (step 6) against `examples/starter/treatments/stub/stub/script.json`.
7. **Keep the two skills aligned:** the sections of `templates/EXPERIMENT.md` are what `run-experiment` reads.
8. **Run** `tests/skills/` and all end-of-iteration checks in [AGENTS.md](../../../AGENTS.md#enforcement--definition-of-done).
9. **Update the verification line below.**

**Verification status:** rewritten for the 1.0 flow runner. Mechanical checks are in `tests/skills/`. A walkthrough on an unrelated domain must be recorded in the PR.
