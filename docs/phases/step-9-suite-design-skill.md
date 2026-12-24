# Step 9 Build Spec: Vendor-Agnostic Suite-Design Skill

> **Status:** Normative. A **draft of the skill already exists** (written against these docs before the runner was implemented); Step 9 verifies and finalizes it against the real implementation.
> **Read this when:** Verifying, testing, updating, or extending the `suite-design` skill under `.claude/skills/suite-design/`.
> **Source of truth:** This file defines what the skill must do and how to build and verify it. Rules for suites live in [../guides/suite-authoring.md](../guides/suite-authoring.md) and [../adapters/python-subprocess-gate.md](../adapters/python-subprocess-gate.md); the skill links to them and never restates them.

---

## 1. Purpose

Give any AI assistant (and the human it works with) a guided, interactive path from "I want to find out whether X helps" to a validated Suite Pack, a planned set of arms, a finished experiment, and an honestly written report. The skill covers three jobs together:

1. **Know the format:** produce files that are correct against `suite/v1`, `scenario/v1`, and the adapter specs.
2. **Design the experiment:** help the user decide what to examine, how many arms and replicates to run, how to split the domain into tasks, and what each metric can and cannot tell them.
3. **Operate the tool:** run `validate`, dry runs, pilot runs, real runs, resume, `status`, and `report`, and help interpret the results.

It is a **playbook plus templates**, not code. It adds **no CLI command** and no runtime dependency.

---

## 2. Vendor-Agnostic Rules

The skill must work in any agent that can read Markdown files, and degrade gracefully in a plain chat.

- **Format:** one directory of plain Markdown. `SKILL.md` starts with YAML frontmatter containing only `name` and `description` (the common denominator across agent skill systems).
- **No tool names:** never say "use the Bash tool" or reference a vendor feature (slash commands, subagents, plugins). Write actions as `Run: <command>` and, for agents without shell access, "ask the user to run it and paste the output".
- **Discover, do not assume:** the skill starts by running `agenttrial schemas --json` and `agenttrial adapters --json` and plans only with what they report.
- **Machine output first:** always prefer `--json` outputs over parsing prose.
- **Single source of truth:** the skill holds the conductor script and design heuristics (new content). Format rules, error semantics, and interpretation rules live in the existing docs; the skill tells the agent to read them (checkout path, or the repository copy if there is no checkout).
- **Phase 1 honesty:** Phase 1 supports Python systems exposed as an in-process `handle(dict) -> dict` object (see the gate spec). If the user's problem does not fit (web UI, networked service, database-bound, non-Python), the skill says so plainly at stage 2 and stops, instead of inventing a workaround.

---

## 3. Directory Layout

The skill lives in `.claude/skills/suite-design/`, where Claude Code discovers project skills automatically. The content stays vendor-agnostic (section 2), and other agents use the same directory by copying or referencing it (section 8).

```text
.claude/skills/suite-design/
  SKILL.md                    # conductor: stages, gates, interaction rules (max 300 lines)
  references/
    experiment-design.md      # what to examine, arms, replicates, budget, confounds (max 150 lines)
    task-splitting.md         # how to decompose a domain into blind, incremental tasks (max 150 lines)
    scenario-writing.md       # scenario cookbook, supersedes, hooks, reference + mutants via stub (max 150 lines)
    validate-errors.md        # validate error -> cause -> fix table (max 150 lines)
    interpreting-results.md   # reading REPORT.md and run-log.jsonl honestly (max 150 lines)
  templates/
    EXPERIMENT.md             # experiment brief the skill maintains across stages
    suite/                    # byte-identical copy of examples/minimal-v1/ (guarded by a test);
                              # a placeholder README.md stands in until that fixture exists
```

The maintenance checklist for keeping the skill correct lives at the end of `SKILL.md` ("Maintaining this skill"), next to the content it protects.

---

## 4. Interaction Protocol (Put in `SKILL.md`)

The skill is **step by step and interactive**. These rules are normative:

1. **One stage at a time.** Announce `Stage N of 8: <name>` and its goal. Never run ahead.
2. **At most three questions per message.** Offer a recommended default for each ("Recommended: 2 arms. OK?"). Explain in one sentence why the question matters.
3. **Gate every stage.** End with a short decision summary and ask: confirm, change, or go back. Record confirmed decisions in `EXPERIMENT.md` (template in section 6) before moving on.
4. **Confirm before side effects:** before writing or overwriting files (show the file tree first), and before any run that calls a model.
5. **Spend gate.** Before a paid run, show the cost estimate (section 5, stage 7), the number of arms, replicates, and tasks, and require an explicit "run".
6. **Secrets.** Ask only for the **name** of the environment variable holding an API key, never the value. Never write keys to any file.
7. **Be informative while running.** After each command, summarize what happened in plain language (what ran, which arm, which task, pass or stop reason, cost so far) and say what comes next. For long runs, tell the user how to watch progress (`agenttrial status <experiment_id>`) and which exit codes mean what.
8. **Never hide problems.** Report provider errors, stalls, validation failures, and surprising results as they are, with the likely cause and options. Do not retry silently, loosen a scenario to make a run pass, or change limits mid-experiment without telling the user why it matters (stage 8).
9. **No shell access fallback:** print the exact command, ask the user to run it, and ask for the output.

---

## 5. The Eight Stages (Content for `SKILL.md`)

Each stage has **Goal, Ask, Do, Done when**. The `Done when` is a checkable condition, so the agent cannot declare a stage finished early.

### Stage 1 - Preflight
- **Do:** run `agenttrial schemas --json` and `agenttrial adapters --json`; check that a Phase 1 Python gate is available. If the command is missing, give the install command from the README and stop.
- **Done when:** both commands succeeded and the supported schema versions and adapters are written into `EXPERIMENT.md`.

### Stage 2 - What do you want to learn?
- **Ask:** (a) What is the question, in one sentence? (b) What do you vary: a context file or guide, a skill or prompt (via `--context`), a model, the agent adapter, or a limit? (c) What outcome matters most: cost to extend, first-try pass rate, regressions and recovery, or code structure?
- **Do:** restate the question as a falsifiable hypothesis with a prediction ("Arm B will need fewer tokens than arm A by task 20"). Check **domain fit** (section 2, Phase 1 honesty). Map the outcome to measures using the table below.
- **Done when:** `EXPERIMENT.md` has the hypothesis, the single variable, the primary outcome, and the domain-fit verdict.

| Question | Vary | Primary measures | Watch out for |
| --- | --- | --- | --- |
| Does a guide or `AGENTS.md` help? | `--context` | cost, iterations, first-try pass, regressions | Context tokens are part of the cost; report them, do not hide them |
| Which model is better? | `--model` | pass and stall rate, cost | Same context, temperature, and limits across arms |
| Does a prompt or skill help? | `--context` | as above | One change at a time |
| Do limits change outcomes? | limits | stall rate, cost | Changing limits mid-run is a recorded deviation |
| Does structure drift differ? | any | `python_ast` metrics (supporting evidence only) | Never gate on structure |

### Stage 3 - Design the arms
- **Ask:** budget ceiling (money and time), and how strongly they want to claim a result.
- **Do:** recommend using the guidance in `references/experiment-design.md`: default **2 arms** (control vs treatment, one variable); **3 arms** only for an ablation or dose-response (for example none, short guide, long guide) or a two-model comparison; avoid more than 4. Recommend **replicates (`--run-id run-01`, `run-02`, ...)**: one run is a baseline, not a verdict; suggest 3 or more per arm when the budget allows. Define identical settings across arms except the variable. Decide the limits **now**, for all arms, so no one needs to raise them mid-run.
- **Done when:** `EXPERIMENT.md` lists arms (name, what differs), replicates, shared settings, limits, and the budget ceiling.

### Stage 4 - Choose the domain and its public interface
- **Ask:** what system should the agent build, and what are its operations?
- **Do:** help the user choose a domain that grows by accumulation (several entities, rules between them, state over time) so that later tasks stress earlier code. Define the public interface as the `handle(request: dict)` envelope: operation names, request fields and types, response `data`, and error codes. Draft the `standing_brief.md` from it (public contract and domain vocabulary only, never architecture advice).
- **Done when:** the operation list and error-code list are confirmed, and a brief draft is saved in the working directory.

### Stage 5 - Split into tasks
- **Do:** follow `references/task-splitting.md`. Propose an ordered task list (title and one-line contract per task) for the user to edit. Start with a **pilot slice** (5 to 8 tasks) even if the plan is longer.
- **Done when:** the user approved the ordered list, each task has one observable contract, and no task mentions a future task.

### Stage 6 - Write the suite
- **Do:** show the file tree, get confirmation, then generate files from `templates/suite/`: `suite.json`, `standing_brief.md`, `tasks/*.md`, `scenarios/*.json`, optional `hooks.py`. Follow `references/scenario-writing.md`. Then loop: run `agenttrial validate <suite> --json`, explain each error using `references/validate-errors.md`, fix, repeat until `valid` is true; then run `agenttrial inspect <suite> --json` and show the task order.
- **Quality gate (reference and mutants):** write a small test-only reference implementation as a **stub script** and run it as an arm (`--agent stub --stub-script`): every task must pass. Then create at least one deliberately wrong variant per important rule; each must **stall or fail** at the right task. This is how scenarios are shown to catch real defects, using only the existing `stub` agent.
- **Done when:** `validate` is clean, the reference stub run passes all tasks, and each mutant fails.

### Stage 7 - Pilot, estimate, and launch
- **Do:** run the pilot on one arm and a small slice, for example `agenttrial run --suite <suite> --arm <control> --agent direct_api ... --tasks task_01..task_03`. Read per-iteration tokens and cost from the run (`status`, `report --json`), then extrapolate: `estimate = arms x replicates x tasks x iterations_per_task x cost_per_iteration`, and tell the user costs usually grow on later tasks as the code grows (a planning heuristic, not a rule). If pricing is unknown the estimate is `n/a`: say so and ask for a price or a ceiling.
- **Spend gate:** show the estimate and the exact commands for every arm and replicate. Require an explicit "run".
- **Done when:** the user approved the commands and the experiment id, and the commands are saved in `EXPERIMENT.md`.

### Stage 8 - Run, monitor, report
- **Do:** run the arms in the agreed order. After each command, narrate the result. Map exit codes to actions: `6` stall (resumable; explain that raising a limit is a recorded deviation and that comparable arms should then use the same limit or the deviation must be stated), `7` provider or network error (wait, then resume), `5` conflict or lock (read the message), `3` validation failure (stage 6 loop). Use `status` to show progress and `report` when arms finish.
- **Write-up:** follow `references/interpreting-results.md`: state the question, setup, per-arm and per-replicate results side by side, every recorded note (limit changes, forks, resumes), caveats (replicate count, unknown costs), and what the experiment does **not** show. Suggest the next experiment as a single changed variable.
- **Done when:** every planned arm and replicate has finished or has a stated reason, the report was generated, and a write-up draft exists with its caveats.

---

## 6. Content Requirements for the References and Templates

**`references/experiment-design.md`** must cover: choosing the variable; arm count and replicate guidance with budget trade-offs; the confounds checklist (same model, temperature, limits, standing brief, and tool set across arms; context size as part of cost; ordering and time-of-day effects on provider behavior; nondeterminism even at temperature `0`); the meaning of each primary measure; when a result is a baseline and when it supports a claim.

**`references/task-splitting.md`** must cover (as starting heuristics, labelled as such):
- Task shape: one business capability per task, 150 to 400 words, concrete request and response examples, error codes spelled out, no implementation hints, no future leakage.
- Progression: foundation first (entities, validation), then additive features, then rules that cross entities, then a few deliberate reversals (`supersedes`) once the system has some weight, then late cross-cutting changes that touch many places, and optionally one scale or performance budget.
- Size: pilot of 5 to 8 tasks; full experiment of 15 to 40; later tasks cost more because the code is larger.
- Calibration: a task the reference implementation cannot satisfy within a small change is too big; split it.
- Scenario density: 2 to 6 scenarios per task, including at least one that exercises earlier behavior.

**`references/scenario-writing.md`** must cover: scenario anatomy (link to the gate spec for the rules); happy path, validation error, boundary, idempotency, and cross-task interaction patterns; exact-equality pitfalls (exact key sets, strict scalar types); `supersedes` for reversals; `repeat` for volume; opt-in hooks for cross-cutting invariants only; determinism (no wall-clock, random ids, or network); the reference-and-mutants workflow from stage 6 using the stub agent.

**`references/validate-errors.md`:** a table of every `validate` error the CLI can emit (taken from `cli.md` and the schema rules) with cause and fix. Keep it in sync by the test in section 7.

**`references/interpreting-results.md`:** the honest-reporting rules: list replicates individually and never average; a single run is a baseline; `n/a` cost means unknown, not zero; recorded notes (`limits_changed`, `task_resumed`, `arm_forked`, `runner_changed`) are confounds to state; forked arms do not include inherited cost; do not attach verdicts the tool did not compute. If a separate analysis playbook is added to `docs/` later, it becomes the single source and this file becomes a link.

**`templates/EXPERIMENT.md`:** headings for question and hypothesis, variable, primary outcome, domain-fit verdict, arms, replicates, shared settings, limits, budget ceiling, operation list, task list, commands, experiment id, results, caveats, next experiment. The skill keeps it updated after each gate. It lives in the **user's** suite or experiments repository, never in the runner repository.

**`SKILL.md` frontmatter** (front-load the trigger words in the description):

```text
---
name: suite-design
description: Design an agenttrial experiment and write its Suite Pack step by step. Use when the user wants to compare AI coding setups (context files, models, prompts, skills) on a domain, split a problem into tasks, choose arms and replicates, write and validate scenarios, run the experiment, or read its report.
---
```

---

## 7. Build and Verification Order

**Already done (pre-implementation draft):** `SKILL.md` with the eight stages and interaction rules, the five references, `templates/EXPERIMENT.md`, and the placeholder `templates/suite/README.md`. They were written from the docs only, so none of the commands, error wording, or the stub script format has been exercised against a running tool.

**Step 9 work, in order (use the "Maintaining this skill" checklist at the end of `SKILL.md` as the detailed list):**
1. Replace `templates/suite/` with a byte-identical copy of `examples/minimal-v1/` and make `agenttrial validate templates/suite` pass.
2. Verify every command and flag in the skill against the real CLI; fix exit-code actions.
3. Regenerate `references/validate-errors.md` from the real validator's messages.
4. Verify the stub script format and the reference-and-mutants workflow end to end on the template suite.
5. Replace heuristics with measurements from real runs where they exist.
6. Add `tests/skills/` (below), then run all end-of-iteration checks in [AGENTS.md](../../AGENTS.md#enforcement--definition-of-done).
7. Do the acceptance walkthrough (section 9) and record the result in the PR.
8. Update the "Verification status" line at the end of `SKILL.md`.

### Automated tests (`tests/skills/`)
- `SKILL.md` frontmatter has `name` and `description` only; the eight stage headings exist in order; line budgets are respected.
- No vendor tool names or vendor-only features appear (denylist test: for example "Bash tool", "Read tool", slash-command syntax).
- All relative links and anchors resolve (the existing link check already covers `docs/`).
- Every `agenttrial` command in a `bash` block parses with the real CLI parser (never executed).
- `templates/suite/` is byte-identical to `examples/minimal-v1/` (copy check, so the template cannot drift) and `agenttrial validate templates/suite` exits `0`.
- Every error code or message listed in `validate-errors.md` is produced by the real validator for at least one negative fixture, and every validator error has a row (completeness check both ways).
- The skill adds no CLI command, no dependency, and no domain-specific identifier to `src/`.

---

## 8. Installing and Using It

The skill is a directory. Use the one that matches your agent:

| Your agent | How to install |
| --- | --- |
| Claude Code, working in this runner repository | Nothing to install: the skill is in `.claude/skills/suite-design/` |
| Claude Code, working in your own suites repository | Copy `suite-design/` to `.claude/skills/suite-design/` there (or to your user-level skills directory) |
| An agent with its own skills directory convention | Copy `suite-design/` into that directory |
| Any agent that reads `AGENTS.md` | Add one line to your repository's `AGENTS.md`: "To design an agenttrial experiment or suite, follow `<path>/suite-design/SKILL.md` step by step." |
| Chat without file access | Paste `SKILL.md` into the conversation and paste each referenced file when asked |

Recommended working directory: your own suites repository (not the runner repository), so `EXPERIMENT.md` and the suite are versioned together. Start the conversation with: "Use the suite-design skill. I want to find out whether ..."

---

## 9. Acceptance (Manual, Recorded in the PR)

Automated tests cannot judge the conversation, so run the skill twice with a real agent on **two toy domains** that are unrelated to each other (neither is a real benchmark suite and neither is added to this repository):

- The resulting suites pass `agenttrial validate` with no errors.
- The reference stub run passes every task, and at least one mutant fails at the intended task.
- The conversation never asked for more than three questions at once, never wrote a file or started a paid run without confirmation, and never asked for an API key value.
- `EXPERIMENT.md` reflects every confirmed decision.
- A pilot run with the stub agent completes the full path through `report`, and the write-up lists its caveats.

**Done when (Step 9):** the skill is verified against the real implementation using the checklist in `SKILL.md`, all `tests/skills/` tests pass, the acceptance notes are in the PR, the verification line in `SKILL.md` is updated, and all end-of-iteration checks in AGENTS.md pass.
