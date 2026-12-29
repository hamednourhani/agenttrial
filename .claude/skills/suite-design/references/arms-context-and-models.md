# Arms, Context, Provider, and Model Choices

Read at step 4. This page covers what each arm can differ in, how to prepare the context files an arm gets, and how to choose a provider and model. The decision rules about the number of arms and runs are in `experiment-design.md`.

## 1. What an arm can differ in (blueprint flags)

| Lever | Flag | Use it to test | Frozen in |
| --- | --- | --- | --- |
| Context files | `--context <file-or-folder>` (repeatable) | guides, rules, architecture notes, prompt or skill text | `arms/<arm>/treatment.yaml` plus a copy of each file |
| Model | `--model <name>` | model A vs model B | the treatment |
| Endpoint and key | `--base-url`, `--api-key-env` | provider A vs provider B (the key is a variable name, never a value) | the treatment (the name only) |
| Temperature, reasoning | `--temperature <float or none>`, `--reasoning-effort <level>` | sampling or reasoning effect | the treatment |
| Prices | `--price-input-uncached`, `--price-input-cached`, `--price-output` (USD per 1M tokens) | a cost in the report; keep identical across arms | the treatment |
| Limits | `--max-rounds`, `--max-task-tokens` | budget only; may change on resume (say so) | the run record |

The suite itself never changes between arms. Anything about an arm (guide, model, caps) stays outside the suite. A different flow or stage change is a treatment file written by hand (see the schemas).

## 2. Preparing context for an arm

- **One concern per file** (for example `architecture.md`, `testing-rules.md`). It keeps ablations clean: an arm can drop one file.
- **Order matters.** Files and folders are shown to the agent in the order of the flags; folders expand in sorted order. Decide the order once and keep it.
- **Text only, UTF-8.**
- **Size is a cost.** Every round pays for the context tokens. Tell the user roughly how many tokens each guide adds (about 4 characters per token); the cost is reported, not hidden.
- **No answers inside guides.** A guide gives general working rules, never hints about specific tasks or scenarios.
- **Store guides outside the suite** (for example in a `guides/` folder beside it). They are copied into the experiment when the arm is created, so later edits never change a finished or running arm.
- **Control arm:** no `--context` at all.
- Ask who writes the guide. If the user wants help drafting it, draft from what they say works for them; do not invent rules they did not state.

## 3. Choosing a provider and model

The blueprint's agent speaks the **OpenAI-compatible chat completions API** with native function calling (six file tools). That covers OpenAI, DeepSeek, OpenRouter, Gemini's OpenAI-compatible endpoint, and local servers that speak the same API. Not supported by this blueprint: command-line coding agents, other API shapes (use a compatible gateway), streaming. A command-line agent would be a different stage. The free `stub` agent proves suites and dry runs; it is not for results.

Collect and confirm with the user:
- **Base URL** (`--base-url`) and **key variable name** (`--api-key-env`). The variable must exist in the shell that runs the command. Never ask for the value.
- **Model name** exactly as the provider spells it. The agent records the served model; if it differs from the requested one, that goes in the write-up.
- **The same endpoint for all arms** unless the question is about providers.

Pricing: a cost needs all three `--price-...` flags, with the **same values on every arm**. Without them the report shows `n/a`, never `$0`. Ask the user to read the prices from the provider's page and record the date in `EXPERIMENT.md`.

## 4. Fork: share a prefix or swap a treatment mid-stream

`--fork-from [<source_exp>/]<arm>[:<run_id>][@<task_id>]` starts a new run from another run's code after a finished task (same experiment or another). Use it only when the question is "what if the treatment changes at task N", or when a long shared prefix is expensive. The forked run does not include the inherited cost or the inherited tasks' behavior as its own. Say this plainly; it is a different question from two arms started from scratch.

## 5. Checklist before leaving step 4

- [ ] Each arm has a name (letters, digits, `.`, `_`, `-`) and a stated difference.
- [ ] Each context file is listed, ordered, text-only, and stored outside the suite.
- [ ] Provider, base URL, key variable name, and model are identical across arms (unless that is the variable).
- [ ] Prices recorded with a date, or `n/a` accepted explicitly.
- [ ] Limits and temperature decided once for all arms.
