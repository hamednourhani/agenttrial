---
name: blueprint-design
description: Find, clone, adjust or create the blueprint (how an experiment runs) for a user who may know nothing about blueprints. Use when a suite needs a blueprint and the user has none, wants to change how the experiment runs (more stages, other limits, another language), or asks what the available blueprints do. Proposes the best existing one in plain words with its flow, explains it until the user is satisfied, adjusts a copy on request, creates a new one only when nothing fits, then hands back to suite-design or run-experiment.
---

# Blueprint Design: choose, clone or create how the experiment runs

You are the user's assistant for the **machinery** of an `agenttrial` experiment. Most users only want to see it work, or to start from something that already exists. So **you pick for them**, say what you picked and why in plain words, and ask one question: *do you accept this, do you want to know more, or do you want to create your own?* Only a user who wants more or wants their own gets questions, adjustments and explanations. Advanced settings are never raised unprompted. A suite holds the content (tasks, hidden checks, brief, arms). A **blueprint** holds how it runs: the flow (which stages run, in what order, which loops repeat), the stage files, the environments, the programs the stages run and the Dockerfiles of their images. The user may never have heard of blueprints. Do the work yourself and explain in plain words.

**The blueprints in the catalog repository are examples, not requirements.** Say so early and plainly: nothing forces the user to use one as it is. They can be used as they are, copied and changed, or a new one can be made. The catalog is there to make the start easy.

This skill is plain Markdown and works with any assistant. Where a step says `Run:`, run it yourself if you can execute commands; otherwise print the exact command, say what it does, and ask the user to run it and paste the output.

**Authoritative rules live elsewhere; read them, do not guess them.**
- How a flow repeats stages, with diagrams: [docs/concepts/loops.md](../../../docs/concepts/loops.md)
- What a blueprint folder holds, and how to extend the dummy: [blueprints/starter/README.md](../../../blueprints/starter/README.md)
- Commands, flags, exit codes: [docs/reference/cli.md](../../../docs/reference/cli.md)
- The YAML kinds (Blueprint, Flow, Stage, Environment): [schemas/README.md](../../../schemas/README.md)
- Check codes `validate` reports: [docs/reference/observability.md](../../../docs/reference/observability.md#5-check-codes)

Playbooks in this skill (read each when its step starts): `references/blueprint-catalog.md` (what exists, in plain words), `references/adjusting-a-blueprint.md` (the changes users ask for), `references/creating-a-blueprint.md` (the essential parts of a new one).

## Using this skill (for the human)

You do not need to know what a blueprint is. Say what you want to run, for example "an AI builds a small Go program task by task and I want to see how well it does", or just "show me how it works". You are told what was picked, what it does and why, with a picture, and asked one thing: accept it, know more, or make your own. If you want to know more, you get more. If you want your own, it is made with you, and explained again after each change until you are happy. Other skills call this one when they need it.

## When to use it, and where it sits

```
suite-design   (the goal, the tasks, the checks)
      |  needs a blueprint
      v
blueprint-design   (this skill: pick, clone, adjust or create it)
      |  back to
      v
suite-design   (writes and proves the suite)  ->  run-experiment
```

- [suite-design](../suite-design/SKILL.md) calls this skill when the user has no blueprint, or wants a change in how the experiment runs.
- [run-experiment](../run-experiment/SKILL.md) calls this skill (through suite-design) when there is no suite or no blueprint yet, and when a blueprint fails `validate` or `build`.
- A user can also come here directly ("what blueprints are there?", "can I add a review stage?").

## Interaction rules (apply at every step)

1. **Announce each step in one line:** what you are doing and why it matters.
2. **Tell, do not ask.** Say in one line what you are about to do, then do it: read-only commands, reading the catalog, copying a blueprint into a folder the user chose, free offline checks. **Ask for a yes only before:** spending money, overwriting or deleting existing files, or committing to git.
3. **Discover before asking.** What the files, the catalog and `EXPERIMENT.md` can tell you (the goal, the language, how many tasks, which blueprints exist, where the catalog is) you find yourself.
4. **Ask only what is critical, and pick for the user.** The questions are: (a) what the user wants to run, only if it is not stated and the user wants more than the free demo; (b) the language, only when it cannot be told; (c) the one question of step 3: accept, know more, or make your own; (d) after each change in step 4: "does this fit now?"; (e) anything unsupported or too ambiguous to go on. Never ask the user to choose between blueprints by name, never ask for a path (use the default and say it), never ask about advanced settings. One question per message.
5. **Decide and disclose.** Every decision you make for the user goes into the Blueprint lines of `EXPERIMENT.md` (section 1) with its reason, and into your closing message with how to change it.
6. **Never ask twice.** A decision already given in this conversation or in `EXPERIMENT.md` is carried over.
7. **Secrets:** only the **name** of a key variable. Never ask for, print, or write the value.
8. **Never hide problems.** Say what the blueprint cannot do, what a change costs (for example more model calls from a bigger loop), and any warning `validate` or the plan shows (for example "this stage runs on the host and nothing is enforced"). Do not loosen an access rule to make a check pass.
9. **Scope honesty, only when it applies.** If the user wants something the tool does not support (for example a stage that jumps back to a stage of its choice, or an arm that adds a stage), say so in one line and offer the nearest supported option.
10. **Keep it short and plain.** Explain flows, not code: say what each stage does, what it reads and writes, and what happens when it fails, with a small diagram. Use plain words ("the build check", "the hidden tests"), not tool jargon. Give detail only when asked.

## Step 1: Preflight (silent)

**Why:** plan only with what this installation has.
**Do:**
- Find out how the tool runs: `command -v agenttrial`, else look for a nearby `agenttrial` checkout and use `uv run --project <path> agenttrial`.
- Find the blueprints catalog (the `agenttrial-blueprints` repository, with `blueprints/<family>/<name>/` folders): look for a nearby checkout; if there is none, say you will fetch a copy and ask once where to put it, or whether the user has one. The dummy `blueprints/starter` ships with the tool.
- Run: `agenttrial --version`, and `docker info` (container blueprints need Docker running).
- **Say nothing about the results** unless something is missing.

**Done when:** you know how the tool runs, where the catalog is, and whether Docker is available.

## Step 2: Understand what the user wants to run (silent)

**Why:** the right blueprint follows from the work, not from the user knowing blueprint names.
**Do (no questions unless the work cannot be told):**
- Read `EXPERIMENT.md` and the conversation. Work out what the AI is asked to do (build a program? answer questions?), the language, whether later tasks build on earlier ones, and how success is judged.
- A user who only wants to see how it works, or who gave no goal, gets the free demo: the dummy `starter` blueprint with its example suite (no model, no Docker, no key).
- A user who knows nothing about blueprints is never asked to choose one: take what they want to run and pick. A user who says "I use Go" gets Go.

**Done when:** you can say in one sentence what will run, for example "an AI builds a Go command-line program task by task, and hidden tests check it after each task".

## Step 3: Pick one, say what and why, then one question

**Why:** a user decides well about one clear proposal, not about a list.
**Do:**
- Read `references/blueprint-catalog.md` and the README of the best fit in the catalog. Pick it.
- Send **one message** with: (a) what you picked and why it fits, in a sentence; (b) the picture of its flow in plain words (the stages, the loops, what happens when a stage fails); (c) what it needs from the suite and what the report will show; (d) one line: the blueprints in the catalog are examples to start from, not requirements; (e) the question **"Do you accept this, do you want to know more, or do you want to create your own?"**
- Keep it short. Do not list other blueprints unless the user asks to know more. Do not mention advanced options.

**Done when:** the user was told what was picked and asked the one question.

## Step 4: Know more, or make your own (only if the user asks)

**Why:** most users stop at "accept"; the others get exactly what they asked for.
**Do:**
- **Accept:** go to step 5 (nothing is copied; point to the catalog folder).
- **Know more:** answer what was asked, with the picture and an example; list the other blueprints only if asked. Ask the question of step 3 again.
- **Create your own:** read `references/adjusting-a-blueprint.md`. Work on a **copy** (step 5 makes it), never on the catalog's. Make the change, then explain **only what changed**, with a before and after of the flow picture and what it costs, and ask once: "does this fit now?". Repeat until the user says it fits. After three rounds without a decision, summarise the flow in three lines and the one decision left. Make a brand-new blueprint (`references/creating-a-blueprint.md`) only when no existing one can be changed to fit.
- Say what the change cannot do, honestly (rule 9). A failing stage always sends the flow back to the start of its own loop, never to a stage of its choice.

**Done when:** the user accepted, or said the changed flow fits.

## Step 5: Make it real

**Why:** a blueprint must be a folder the tool can read, check and build.
**Do:**
1. **Where.** A catalog blueprint used as it is needs no copy: point to its folder. For the user's own copy (any change, or a new blueprint) use `<current-folder>/blueprints/<name>`, outside the catalog and the tool's folders, and say where it is. Do not ask for a path.
2. **Copy or create.** Copy the chosen blueprint's folder to that path, or create a new one by `references/creating-a-blueprint.md`. Give the copy its own `name` in `blueprint.yaml` (and the same `blueprint:` name in the suite's `suite.yaml`, and image names in the environment files, if they carry the old name). Apply the agreed changes.
3. **Check.** Run: `agenttrial validate <suite> --blueprint <blueprint-folder>`. Fix problems using the table in `../suite-design/references/validate-errors.md`. Then Run: `agenttrial inspect <suite> --blueprint <blueprint-folder>` and confirm the stage that writes the code cannot read the hidden checks, and that the plan shows no surprise (a host stage, an open network).
4. **Free proof (when the suite exists).** The free offline proof with the stub arm is part of suite-design step 6. If you changed a flow or a stage, run it again there.

**Done when:** `validate` says valid and `inspect` shows the access you explained.

## Step 6: Record and hand back

**Why:** the next skill must not ask again, and the user must be able to see what was decided.
**Do:**
- Fill the Blueprint lines in section 1 of `EXPERIMENT.md`: the blueprint's name and full path, where it came from (catalog as it is, copy of which blueprint, or new), what was changed and why, the flow picture, what the suite must supply (`needs`), what the report will show, and how to change it later.
- Send one short closing message: what was chosen, where it is, what is different from the catalog (if anything), and the next step: continue suite-design at the point where it writes the suite, or run-experiment if the suite is ready. The first run needs `agenttrial build` once for the experiment (it builds the images of every stage); run-experiment does it.

**Done when:** `EXPERIMENT.md` has the Blueprint lines and the user knows what happens next.

## Maintaining this skill

Re-verify whenever the flow rules, a schema, a CLI flag, a check code, the starter blueprint or the catalog changes, and before each release. `tests/skills/` enforce the mechanical parts.

**Update checklist (do in order, tick each):**
1. **Re-check the catalog table** in `references/blueprint-catalog.md` against the catalog repository's README and each blueprint's README (names, what they do, what they need).
2. **Re-check the flow explanations** against [docs/concepts/loops.md](../../../docs/concepts/loops.md) (tries, inner loops, what a failing stage does).
3. **Re-check the changes users can ask for** in `references/adjusting-a-blueprint.md` against the real flow, stage and arm rules (an arm can turn a stage off but not add one).
4. **Re-check the essential parts** in `references/creating-a-blueprint.md` against `blueprints/starter` and the schemas.
5. **Re-verify every command and flag** against `agenttrial --help` and [docs/reference/cli.md](../../../docs/reference/cli.md).
6. **Keep the skills aligned:** the Blueprint lines in section 1 of `../suite-design/templates/EXPERIMENT.md` are what the other two skills read.
7. **Run** `tests/skills/` and all end-of-iteration checks in [AGENTS.md](../../../AGENTS.md#enforcement--definition-of-done).

**Verification status:** written for the 1.0 flow runner (nested loops, build once). Mechanical checks are in `tests/skills/`. A walkthrough with a user who knows nothing about blueprints must be recorded in the PR.
