# Paths, Context, Provider, and Model Choices

Read at step 4. This page covers what each path (arm) can differ in, how to prepare the context files a path gets, and how to choose a provider and model within what the tool supports. The decision rules about the number of arms and replicates are in `experiment-design.md`.

## 1. What a path can differ in (Phase 1)

| Lever | Flag | Use it to test | Frozen in |
| --- | --- | --- | --- |
| Context files | `--context <file-or-folder>` (repeatable) | guides, rules, architecture notes, prompt or skill text | `treatments/<arm>/treatment.json` plus a copy of each file |
| Model | `--model <name>` | model A vs model B | `treatment.json` |
| Temperature | `--temperature <float>` or `none` | sampling effect, or reasoning models that reject the parameter | `treatment.json` |
| Response size | `--max-response-tokens <n>` | rarely a variable; keep identical | `treatment.json` initial default (overridable on resume, recorded in `limits_changed`) |
| Limits | `--max-iters`, `--max-task-tokens`, `--auto-smoke-retries`, `--step-cap`, `--request-timeout`, `--provider-retries` | budget or network resilience only | `task_started.limits` / `limits_changed` (changeable on resume, recorded) |
| Metrics | `--metrics <list>` | extra supporting measures; `baseline_git` always runs | `treatment.json` |

The suite itself never changes between paths. Anything about a path (guide, model, caps) stays outside `suite.json`.

## 2. Preparing context for a path

- **One concern per file** (for example `architecture.md`, `testing-rules.md`). It keeps ablations clean: a path can drop one file.
- **Order matters.** Files and folders enter the system prompt in the order of the flags; folders expand in sorted order and skip dot-directories (the skipped ones are recorded). Decide the order once and keep it.
- **Text only, UTF-8.** Binary or non-UTF-8 files are rejected.
- **Size is a cost.** Every turn pays for the context tokens. Tell the user roughly how many tokens each guide adds (about 4 characters per token) and that the cost is reported, not hidden.
- **No answers inside guides.** A guide must give general working rules, never hints about specific tasks or scenarios.
- **Store guides outside the suite** (for example in a `treatments/` folder beside it). They are snapshotted into the experiment when a path is created, so later edits to the live files never change a finished or running path.
- **Control path:** no `--context` at all.
- Ask who writes the guide. If the user wants help drafting it, draft from what they say works for them; do not invent rules they did not state.

## 3. Choosing a provider and model

Supported agent in Phase 1: **`direct_api`, OpenAI-compatible chat completions only**, with native function calling. That covers OpenAI, DeepSeek, OpenRouter, Gemini's OpenAI-compatible endpoint, and local servers that speak the same API. Not supported: command-line coding agents, non-OpenAI API shapes (use a compatible gateway), streaming, parallel tool calls. The offline `stub` agent is for proving suites and dry runs, not for results.

Collect and confirm with the user:
- **Base URL** (`--base-url`). When given, `--api-key-env` is required.
- **Key variable name** (`--api-key-env`). The variable must exist in the shell that runs the command. Never ask for the value.
- **Model name** exactly as the provider spells it. The runner warns if the provider reports a different served model; that goes into the write-up.
- **Same endpoint for all paths** unless the question is about providers.

Pricing:
- Cost is computed from a price for the (host, model) pair. If the runner has none it prints a warning at the start and reports cost as `n/a`; it never shows `$0`.
- To get costs, pass `--price-input-uncached`, `--price-input-cached`, `--price-output` (USD per 1M tokens) when creating each path, with the **same values on every path**. Ask the user to read them from the provider's pricing page and record the date in `EXPERIMENT.md`.
- Without prices the budget gate in the run stage uses tokens only.

## 4. Fork: share a prefix or swap a treatment mid-stream

`--fork-from [<source_exp>/]<arm>[:<run_id>][@<task_id>]` starts a new path from another path's passed task (in the same experiment or in a new separate experiment), keeping its code and history. Cross-experiment forking keeps the baseline experiment focused on one question. Use it only when the user's question is "what if the treatment changes at task N" or when a long shared prefix is expensive. The forked path does not include the inherited cost or the inherited tasks' behaviour as its own. Say this plainly; it is a different question from two paths started from scratch.

## 5. Checklist before leaving step 4

- [ ] Each path has a name matching `^[a-z0-9][a-z0-9._-]{0,63}$` and a stated difference.
- [ ] Each context file is listed, ordered, text-only, and stored outside the suite.
- [ ] Provider, base URL, key variable name, and model are identical across paths (unless that is the variable).
- [ ] Prices recorded with a date, or `n/a` accepted explicitly.
- [ ] Limits and temperature decided once for all paths.
