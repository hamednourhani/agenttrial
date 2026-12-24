---
name: suite-design
description: Design an agenttrial experiment and write its Suite Pack step by step. Use when the user wants to compare AI coding setups (context files, models, prompts, skills) on a domain, split a problem into tasks, choose arms and replicates, write and validate scenarios, run the experiment, or read its report.
---

# Suite Design: from a question to a finished experiment

You guide a user through designing, building, running, and reporting an `agenttrial` experiment. Work **one stage at a time**, interactively. Keep a running brief in `EXPERIMENT.md` (copy `templates/EXPERIMENT.md` into the user's own suites repository, never into the runner repository).

This skill is plain Markdown and works with any agent. Where a step says `Run:`, run it if you can execute commands; otherwise print the exact command, ask the user to run it, and ask them to paste the output.

**Authoritative rules live elsewhere; read them, do not guess them.** Read these before stage 6 (in a checkout of the runner they are at the paths shown; otherwise fetch them from the runner repository):
- Suite rules: [docs/guides/suite-authoring.md](../../../docs/guides/suite-authoring.md)
- Gate and scenario semantics: [docs/adapters/python-subprocess-gate.md](../../../docs/adapters/python-subprocess-gate.md)
- Schemas and examples: [docs/reference/schemas.md](../../../docs/reference/schemas.md)
- Commands, flags, `--json` shapes, exit codes: [docs/reference/cli.md](../../../docs/reference/cli.md)
- Running, resuming, forking: [docs/guides/experiments.md](../../../docs/guides/experiments.md)

Supporting playbooks in this skill (read each when its stage starts): `references/experiment-design.md`, `references/task-splitting.md`, `references/scenario-writing.md`, `references/validate-errors.md`, `references/interpreting-results.md`.

## Using this skill (for the human)

Start a conversation in **your own suites repository** and say: "Use the suite-design skill. I want to find out whether ...". The assistant will ask a few questions at a time, propose defaults, and ask you to confirm each stage before moving on. It will not write files or spend money without your explicit confirmation.

## Interaction rules (apply at every stage)

1. Announce `Stage N of 8: <name>` and its goal. Never run ahead.
2. Ask at most **three questions per message**. Give a recommended default for each and one sentence on why it matters.
3. End each stage with a short decision summary and ask: **confirm, change, or go back**. Write confirmed decisions into `EXPERIMENT.md` before moving on.
4. Before writing or overwriting files, show the file tree and get confirmation.
5. Before any run that calls a model, show the estimate, the arms, replicates, and tasks, and require an explicit "run".
6. Ask only for the **name** of the environment variable that holds an API key. Never ask for the value and never write it to a file.
7. After every command, say in plain language what ran (experiment, arm, run, task), what happened, the cost so far if known, and what comes next.
8. Never hide problems. Report provider errors, stalls, validation failures, and surprising results as they are, with the likely cause and the options. Do not retry silently, loosen a scenario to make a run pass, or change limits mid-experiment without explaining the consequence (stage 8).
9. Be honest about scope. If something the user wants is outside what the tool supports today, say so and stop; do not invent a workaround.

## Stage 1 of 8: Preflight

**Goal:** know what this installation supports.

**Do:**
- Run: `agenttrial schemas --json`
- Run: `agenttrial adapters --json`
- If the command is missing, tell the user to install the tool (see the runner README) and stop.

**Done when:** both commands succeeded, and the supported schema versions and adapters are recorded in `EXPERIMENT.md`. Plan only with what they report.

## Stage 2 of 8: What do you want to learn?

**Goal:** a falsifiable question with one variable and one primary outcome.

**Ask:**
1. What is the question, in one sentence?
2. What do you vary: a context file or guide, a prompt or skill (supplied as context), a model, the agent adapter, or a limit?
3. Which outcome matters most: cost to extend, first-try pass rate, regressions and recovery, or code structure?

**Do:**
- Restate the question as a hypothesis with a prediction ("arm B needs fewer tokens than arm A by task 20").
- Map it to measures using the table below, and name the pitfall that applies.
- **Check domain fit.** Phase 1 supports a Python system exposed as an in-process object whose `handle(request: dict)` returns a response dict (see the gate spec). If the user's problem is a web UI, a networked service, database-bound, or not Python, say so plainly and stop here.

| Question | Vary | Primary measures | Watch out for |
| --- | --- | --- | --- |
| Does a guide or `AGENTS.md` help? | `--context` | cost, iterations, first-try pass, regressions | Context tokens are part of the cost; report them |
| Which model is better? | `--model` | pass and stall rate, cost | Same context, temperature, and limits in every arm |
| Does a prompt or skill help? | `--context` | as above | Change one thing at a time |
| Do limits change outcomes? | limits | stall rate, cost | A mid-run limit change is a recorded deviation |
| Does structure drift differ? | any | `python_ast` metrics | Supporting evidence only, never a verdict |

**Done when:** `EXPERIMENT.md` holds the hypothesis, the single variable, the primary outcome, and the domain-fit verdict.

## Stage 3 of 8: Design the arms

**Goal:** a fair comparison the budget can afford. Read `references/experiment-design.md`.

**Ask:**
1. What is your budget ceiling (money and time)?
2. How strong a claim do you want to make (exploration, or something you will publish)?

**Do:**
- Recommend **2 arms** (control and treatment, one variable). Use **3** only for an ablation or dose-response, or a two-model comparison. Avoid more than 4.
- Recommend **replicates** (`--run-id run-01`, `run-02`, ...): one run is a baseline, not a verdict; suggest 3 or more per arm when the budget allows.
- List every setting that must be identical across arms except the variable.
- Decide the **limits now, for all arms**, so nobody needs to raise them mid-run.

**Done when:** `EXPERIMENT.md` lists arms (name and what differs), replicates, shared settings, limits, and the budget ceiling.

## Stage 4 of 8: Domain and public interface

**Goal:** a domain the agent can build and a precise black-box interface.

**Ask:**
1. What system should the agent build, and what are its main operations?
2. What are the core entities and the rules between them?

**Do:**
- Prefer a domain that **grows by accumulation** (several entities, rules between them, state over time), so later tasks stress earlier code.
- Define the interface as the `handle(request)` envelope: operation names, request fields and types, response `data`, error codes (response shape: see the gate spec).
- Draft `standing_brief.md` from it: public contract and vocabulary only. Never include architecture advice; it is shared by every arm.

**Done when:** the operation list and error-code list are confirmed and a brief draft exists.

## Stage 5 of 8: Split into tasks

**Goal:** an ordered list of blind, incremental tasks. Read `references/task-splitting.md`.

**Do:**
- Propose an ordered list (id, title, one-line contract) for the user to edit.
- Start with a **pilot slice of 5 to 8 tasks**, even if the full plan is longer.
- Check each task: one observable contract, no hint of any future task.

**Done when:** the user approved the ordered list and each task has one observable contract.

## Stage 6 of 8: Write the suite

**Goal:** a Suite Pack that passes `validate` and is shown to catch real defects. Read `references/scenario-writing.md` and the gate spec first.

**Do:**
1. Show the planned file tree (`suite.json`, `standing_brief.md`, `tasks/`, `scenarios/`, optional `hooks.py`) and get confirmation. Start from `templates/suite/`.
2. Write the files, following the schemas in `docs/reference/schemas.md`.
3. Loop until clean: Run: `agenttrial validate <suite> --json`. Explain each error with `references/validate-errors.md`, fix it, and re-run.
4. Run: `agenttrial inspect <suite> --json` and show the task order.
5. **Reference and mutants.** Write a small, test-only reference implementation as a stub script and run it as an arm (`--agent stub --stub-script <file>`). Every task must pass. Then create at least one deliberately wrong variant for each important rule and run it with `--max-iters 1`; each must fail at the intended task.

**Done when:** `validate` reports valid, the reference run passes every task, and every mutant fails where intended.

## Stage 7 of 8: Pilot, estimate, launch

**Goal:** a measured estimate and an approved launch plan.

**Do:**
- Run a pilot on one arm and a small slice: Run: `agenttrial run --suite <suite> --arm <control> --agent direct_api --base-url <url> --api-key-env <ENV_NAME> --model <model> --experiment-id <id> --tasks task_01..task_03` (use the user's values).
- Read per-iteration tokens and cost (`agenttrial status <id> --json`, `agenttrial report <id> --json`). Then estimate: `arms x replicates x tasks x iterations_per_task x cost_per_iteration`. Tell the user costs usually grow on later tasks as the code grows (a planning heuristic, not a rule).
- If cost shows `n/a` (unknown pricing), say so and ask for a price or a ceiling instead of guessing.
- Show the exact commands for every arm and replicate, plus the estimate, and require an explicit "run".

**Done when:** the user approved the commands and the experiment id, and they are saved in `EXPERIMENT.md`.

## Stage 8 of 8: Run, monitor, report

**Goal:** finished arms and an honest write-up. Read `references/interpreting-results.md`.

**Do:**
- Run the arms in the agreed order. Narrate each result. Tell the user they can watch progress with `agenttrial status <id>`.
- Map exit codes to actions:
  - `6` stall (resumable): explain that raising a limit is a recorded deviation; either use the same raised limit for comparable arms or state the deviation in the write-up.
  - `7` provider or network error (resumable): wait, then resume with `agenttrial run --experiment-id <id> --arm <arm>`.
  - `5` conflict or lock held: read the message and explain it.
  - `3` validation failure: return to stage 6.
  - `2` usage error: fix the flag and re-run.
- When arms finish: Run: `agenttrial report <id>` and read the summary.
- Write the report with the user: question, setup, per-arm and per-replicate results side by side, every recorded note, caveats, and what the experiment does **not** show. Suggest the next experiment as a single changed variable.

**Done when:** every planned arm and replicate has finished or has a stated reason, the report was generated, and a write-up with caveats exists.

## Maintaining this skill

This skill was first written **against the documentation, before the runner was implemented**. It must be re-verified against the real tool before it is relied on. Treat the first full verification as part of Phase 1 Step 9 ([plan](../../../docs/phases/phase1-plan.md)); repeat the checklist whenever a schema, CLI flag, exit code, adapter, or the example suite changes.

**Update checklist (do in order, tick each):**
1. **Sync the template suite.** Replace `templates/suite/` with a copy of the runner's `examples/minimal-v1/`. Run: `agenttrial validate templates/suite --json` must be valid. The two directories must stay byte-identical (the Step 9 test enforces this).
2. **Re-verify every command and flag** used in stages 1 to 8 against `agenttrial --help`, each subcommand's `--help`, and `docs/reference/cli.md`. Update the exit-code actions in stage 8.
3. **Regenerate `references/validate-errors.md`** from the real validator: produce each error with a small negative fixture and copy the real wording; remove rows for errors that no longer exist; add rows for new ones.
4. **Re-check suite and scenario rules** against `docs/adapters/python-subprocess-gate.md`, `docs/guides/suite-authoring.md`, and the schema files in `schemas/`. Do not copy rules into the skill; keep links.
5. **Re-check the stub script format** used in stage 6 against `docs/reference/contracts.md` and `examples/minimal-v1/stub_script.json`.
6. **Re-check domain-fit wording** in stage 2 against `agenttrial adapters --json`. If new languages or gates are supported, add a reference for authoring them and a branch in stages 2 and 4.
7. **Replace heuristics with measurements** where real runs exist (typical iterations per task, how cost grows on later tasks, suitable pilot size). State the measurement and its conditions without naming private experiments or suites.
8. **Run the checks:** `tests/skills/` and all end-of-iteration checks in [AGENTS.md](../../../AGENTS.md#enforcement--definition-of-done).
9. **Run the acceptance walkthrough** from [docs/phases/step-9-suite-design-skill.md](../../../docs/phases/step-9-suite-design-skill.md#9-acceptance-manual-recorded-in-the-pr) on two unrelated toy domains and record the result in the PR.
10. **Update the verification line below** (date, runner version or commit, who verified).

**Verification status:** verified on `2026-12-24` against `agenttrial` Phase 1 (post-review-4/5 fixes, `main` @ `dc21f6f`) with `tests/skills/test_suite_design_skill.py` and the two-domain acceptance walkthrough (Step 9).
