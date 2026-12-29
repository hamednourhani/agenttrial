# Experiment Design: variable, arms, replicates, budget, confounds

Read at step 2 and step 4. These are planning heuristics, not rules. State them as recommendations and let the user decide.

## 1. One question, one variable

An experiment answers one question by changing **one thing**. If the user wants to change two things (a guide and a model), run two experiments, or use arms that isolate each change (see ablations below).

What can vary (the treatment flags of the blueprint; another flow changes its own treatment file):
- **Context** (files the arm's `treatment.yaml` places in the workspace): rules, guides, architecture notes, prompts, skill text. This is how guides and skills are tested.
- **Model** (`MODEL` in the arm) behind the same OpenAI-compatible endpoint.
- **Limits** (`--max-rounds`, and a stage's own budget such as `MAX_TASK_TOKENS` in the agent stage's `run.env`): useful only when the question is about budgets.

## 2. Number of arms

| Situation | Arms | Example |
| --- | --- | --- |
| Does X help? | 2 | no guide vs guide |
| Which of two models? | 2 | model A vs model B, same context |
| Which part of a guide matters? (ablation) | 3 | none, short guide, full guide |
| Dose-response | 3 | none, one page, five pages |
| Anything larger | avoid | cost grows linearly with arms; split into several experiments |

Always include a **control** arm with no treatment (the same arm folder without the context files).

## 3. Replicates

- Model output is nondeterministic even at temperature `0` (providers batch and update models). A single run is a **baseline**, not a verdict.
- Recommend **3 or more replicates per arm** (`--run-id run-01`, `run-02`, ...) when the budget allows. Runs are listed individually in reports; the tool never averages them.
- With one replicate, the write-up must say so and avoid words like "proves" or "significant".

## 4. Same everything except the variable

Hold these identical across arms:
- model, temperature, `--max-response-tokens`
- suite snapshot (guaranteed: all arms of one experiment share the frozen snapshot)
- standing brief and task prompts (part of the suite)
- limits (decide them once, up front, for all arms)
- the endpoint (`BASE_URL` in the arm), because providers differ in caching and speed

Known confounds to name in the write-up:
- **Context size is part of the cost.** A guide adds input tokens on every turn; report it, do not hide it.
- **Provider behavior over time** (load, caching, model updates): run arms close together in time and note the dates.
- **Rate limits and retries** inflate wall time; cost and tokens are more comparable than wall time.
- **Limit changes mid-run** (a higher `--max-rounds` on resume) are deviations; say so. If one arm needed a raise, either re-run the others with the same limit or state the deviation.
- **Forked arms** start from another arm's code, so they test a different question (continuing someone else's code) and do not include the inherited cost.

## 5. What the measures mean

| Measure | Meaning | Caution |
| --- | --- | --- |
| Pass or stall per task | Did the cumulative black-box gate pass within the limits | A stall can be a limit effect, not inability |
| First-try pass | Passed in round 1 | Sensitive to task difficulty calibration |
| Rounds, tokens, cost | Cost to extend | Cost `n/a` means unknown pricing, not zero |
| Regressions and recovery | Earlier behavior broke, and how long it took to fix | Needs scenarios that exercise earlier behavior |
| metrics stage | Size and structure of the final code | Supporting evidence only; never the verdict |

## 6. Budget

- Plan from a **pilot**, not from a guess: run one arm on 3 tasks and read the measured cost per round (run-experiment skill, pilot stage).
- `estimate = arms x replicates x tasks x rounds_per_task x cost_per_round`; later tasks usually cost more because the code is larger.
- If the estimate is above the ceiling, cut in this order: replicates beyond 3, tasks (shorter suite), then arms. Do not cut the control.

## 7. When a result supports a claim

- **Baseline:** one replicate per arm. Describe what happened; do not generalize.
- **Suggestive:** 3 or more replicates per arm with arms clearly separated and the same direction in every replicate.
- **Never claim:** statistical significance (the tool computes none), or causes beyond the single variable changed.

## 8. Single attempt when feedback would leak answers

When a failed check shows the expected value (as gate feedback does), a second round lets a path read the answers and pass. For questions about whether the agent knows something, run each repeat with `--max-rounds 1` and repeat the flag on every command (a resume may change limits, so state them each time). Mention the decision in the "Decided for you" list.

