# Step 9 Build Spec: Vendor-Agnostic Skills (`suite-design` and `run-experiment`)

> **Status:** Normative. Both skills exist in `.claude/skills/`; Step 9 verifies and finalizes them against the real implementation and keeps them verified.
> **Read this when:** Verifying, testing, updating, or extending a skill under `.claude/skills/`.
> **Source of truth:** This file defines what the skills must do and how to verify them. Rules for suites live in [../guides/suite-authoring.md](../guides/suite-authoring.md) and [../adapters/python-subprocess-gate.md](../adapters/python-subprocess-gate.md); run-time behavior lives in [../reference/cli.md](../reference/cli.md) and [../reference/observability.md](../reference/observability.md). The skills link to them and never restate them.

---

## 1. Purpose

Give any AI assistant (and the human it works with) a guided, interactive path from "I want to find out whether X helps" to a finished, honestly analysed experiment. Two skills split the work at the point where money is first spent:

| Skill | Job | Ends with |
| --- | --- | --- |
| `suite-design` | Decide the question, what to test, the task sequence, the paths (arms) and their context, provider, model, prices, limits, and storage locations; write, validate, and prove the Suite Pack | A validated suite, a proven reference and mutants, and an approved plan in `EXPERIMENT.md` |
| `run-experiment` | Check readiness, confirm the results location, pilot and estimate, choose the run mode, run or hand over commands, monitor, handle stalls, report, share paths, analyse | Reports and artifacts the user can find, and an analysis with caveats |

They are **playbooks plus templates**, not code. They add **no CLI command** and no runtime dependency. They share one brief, `suite-design/templates/EXPERIMENT.md` (section 0 and sections 1 to 9 kept by `suite-design`, 10 to 13 by `run-experiment`).

---

## 2. Vendor-Agnostic Rules

- **Format:** one directory of plain Markdown per skill. `SKILL.md` starts with YAML frontmatter containing only `name` and `description` (front-load trigger words).
- **No tool names:** never say "use the Bash tool" or reference a vendor feature. Write actions as `Run: <command>` and, for assistants without shell access, "ask the user to run it and paste the output".
- **Discover, do not assume:** start from `agenttrial adapters --json` and `agenttrial schemas --json`; plan only with what they report.
- **Machine output first:** prefer `--json`.
- **Single source of truth:** skills hold the conductor script and heuristics. Format rules, error semantics, and reading rules live in `docs/`; skills link to them (checkout path, or `agenttrial guide <topic>` and `agenttrial schemas show <kind>` when there is no checkout).
- **Phase 1 honesty:** supported today are the `direct_api` agent (OpenAI-compatible chat endpoints only), the offline `stub`, the Python in-process `handle(dict) -> dict` gate, and the `baseline_git` and `python_ast` metrics. Anything else is said plainly and offered the nearest supported option.
- **Use every capability in the right place:** a test enforces that every CLI command and every `run` flag is mentioned by a skill (section 6), so a new flag cannot ship without deciding where the skills use it.

---

## 3. Directory Layout

```text
.claude/skills/
  suite-design/
    SKILL.md                    # 7 steps, interaction rules, maintenance checklist (max 300 lines)
    references/
      experiment-design.md      # variable, arms, replicates, budget, confounds
      task-splitting.md         # decomposing a domain into blind, incremental tasks
      scenario-writing.md       # scenarios, supersedes, hooks, reference and mutants via stub
      arms-context-and-models.md # path levers, preparing context, provider and model, pricing, fork
      validate-errors.md        # validate error -> cause -> fix, complete both ways with the validator
    templates/
      EXPERIMENT.md             # shared experiment brief, 13 sections
      suite/                    # byte-identical copy of examples/minimal-v1/ (guarded by a test)
  run-experiment/
    SKILL.md                    # 5 steps, interaction rules, maintenance checklist (max 300 lines)
    references/
      commands.md               # decision cookbook for run-time commands and flags
      monitoring-and-triage.md  # states, exit codes, warnings -> what to tell the user
      interpreting-results.md   # reading and writing up results honestly
```

Every reference is at most 150 lines. The maintenance checklist of each skill is at the end of its `SKILL.md`.

---

## 4. Interaction Protocol (in both `SKILL.md` files)

The design goal is **minimal burden on the user**: the assistant does the work, asks only what is critical, and reports at the end.

1. **Announce each step in one line:** what and why it matters.
2. **Tell, do not ask.** One line on what is about to happen, then do it (read-only commands, new files in folders the user chose, free offline runs, the planned runs after the go-ahead). Ask for a yes only before spending money, overwriting or deleting existing files, changing a paused or finished run, or committing to git.
3. **Discover before asking:** how the tool runs, key variable names, existing suites and results folders, material the user pointed to.
4. **Ask only what is critical:** the goal (if missing), provider and model (only when not discoverable), where to store the suite and the results (always asked, with full proposed paths), anything unsupported or blocking, the single spend gate, and decisions that change results (raising a limit after a stall, forking). One question per message.
5. **Decide and disclose:** every decision made for the user goes into `EXPERIMENT.md` ("Decided for you", with reasons) and into the final feedback message with how to change it.
6. **Never ask twice;** confirmed decisions carry over.
7. **Secrets:** only the environment variable **name**; never ask for, print, or store the value.
8. **Never hide problems;** report warnings, errors, stalls, and surprises with cause and options. A run invalidated by a command mistake may be re-run under a new run id, disclosed, with the invalid run kept in the write-up.
9. **Scope honesty only when it applies:** discovery results are not announced; limits are mentioned only when the user asks for something unsupported, with the nearest supported options.
10. **Keep it short and plain:** each message opens with done, now, next in plain words; no tool jargon unless the user uses it; detail only on request.

---

## 5. The Steps

### `suite-design` (7 steps)
1. **Preflight (silent):** detect how the tool runs; `adapters --json`, `schemas --json`; say nothing about the results.
2. **Goal and fit:** ask for the goal only if missing; hypothesis, variable, outcome; map unsupported goals to the nearest supported design (for example fact questions become one-word exact-match answers).
3. **Understand and crunch:** read the user's material or build the domain; extract operations, rules, invariants; interface and brief; decide the number and order of tasks; write scenarios; coverage table; one short plain explanation.
4. **Runs and settings:** control plus one treatment, three repeats; write context files; infer provider and model; limits (single attempt when feedback would leak expected values); metrics.
5. **Locations (critical, always ask):** propose full paths for the suite and the results in one message.
6. **Write, validate, prove (no questions):** write files, `validate` loop, `inspect`, free reference and wrong-variant proof in a scratch folder.
7. **Hand off and give feedback:** one short message with what was built, where, and the "Decided for you" list, then continue into `run-experiment`.

### `run-experiment` (5 steps)
1. **Readiness (silent):** plan, suite, `adapters`, `validate`, `inspect`, key variable set, context files exist, git state.
2. **Go-ahead (the one spend gate):** one message with what will run, estimate, first actions, default run mode (one type of run at a time, assistant runs, reports after each); the results folder is asked here only if missing; "Start?". Pilot only for large plans. Limit flags repeated on every command.
3. **Run and monitor:** commit the suite if needed, run each planned run, one report line per run end, explain warnings, no stopping for routine ones.
4. **Handle problems:** exit `7` resumed once with a note; exit `6` left as a result unless the user's goal needs a higher limit (then ask); other exits stopped and explained; invalid runs disclosed.
5. **Report, share, feedback:** `report`, one feedback message with results, notes, caveats, what the experiment does not show, the artifact paths, the decided-for-you list, and one next experiment.

Each step ends with a checkable Done-when. Steps are internal structure; users see plain progress lines.

---

## 6. Build and Verification

**Automated tests (`tests/skills/`):**
- Frontmatter has `name` and `description` only; the steps exist in order with the expected count per skill (7 and 5); maintenance section and verification line present; line budgets respected; each skill has exactly its expected references.
- The interaction contract phrases are present in both skills, and each skill covers its required behaviors (silent preflight, crunching and coverage table, always asking for locations, single attempt, scratch proof, the one spend gate, limits not remembered, stall handling, invalid runs, report and feedback).
- No vendor tool names or vendor-only features appear anywhere under `.claude/skills/`.
- Every `agenttrial` command in the skills parses with the real CLI parser (never executed), and at least 25 are present.
- Every CLI command and every `run` flag is mentioned somewhere in the skills (capability coverage).
- The two skills link to each other and share one brief template.
- `templates/suite/` is byte-identical to `examples/minimal-v1/` and validates.
- Every code in `validate-errors.md` is produced by the real validator for a negative fixture, and every validator code has a row.
- The reference-and-mutants workflow runs end to end with the stub on the template suite (reference passes, mutant stalls with exit `6`).

**Manual verification (Step 9):** follow each skill's "Maintaining this skill" checklist, then the acceptance walkthrough in section 8. Update both verification lines.

---

## 7. Installing and Using Them

| Your agent | How to install |
| --- | --- |
| Claude Code, working in this runner repository | Nothing to install: both are in `.claude/skills/` |
| Claude Code, working in your own suites repository | Copy `suite-design/` and `run-experiment/` to `.claude/skills/` there (or to your user-level skills directory); keep them side by side because they link to each other |
| An agent with its own skills directory convention | Copy both directories into it, side by side |
| Any agent that reads `AGENTS.md` | Add: "To design an agenttrial experiment follow `<path>/suite-design/SKILL.md`; to run and analyse one follow `<path>/run-experiment/SKILL.md`." |
| Chat without file access | Paste `SKILL.md` and each referenced file when asked |

Recommended working directory: your own suites repository (not the runner repository), so `EXPERIMENT.md` and the suite are versioned together. Start with: "Use the suite-design skill. I want to find out whether ...", and later "Use the run-experiment skill. My plan is in EXPERIMENT.md."

---

## 8. Acceptance (Manual, Recorded in the PR)

Automated tests cannot judge a conversation. Run both skills with a real assistant on **two unrelated toy domains** (neither is added to this repository) and record:

- Suites pass `agenttrial validate`; the reference stub run passes every task and at least one mutant fails where intended.
- The conversation asked only the goal, the provider and model when not discoverable, the two locations, and the single go-ahead; never asked an already-answered question; never asked for an API key value; and ended with a feedback message listing what it decided.
- A run goes through go-ahead, run, monitor, report, and the shared paths message, and the feedback lists caveats.
- A deliberate stall (for example `--max-iters 1` against a failing stub) is reported as a result, and the assistant asked before raising a limit.
- `EXPERIMENT.md` reflects every confirmed decision.

**Done when (Step 9):** both checklists are complete, all `tests/skills/` tests pass, the acceptance notes are in the PR, both verification lines are updated, and all end-of-iteration checks in [AGENTS.md](../../AGENTS.md#enforcement--definition-of-done) pass.
