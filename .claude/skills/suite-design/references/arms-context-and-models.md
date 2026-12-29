# Arms, Context, Provider, and Model Choices

Read at step 4. This page covers what each arm can differ in, how to prepare the context files an arm gets, and how to choose a provider and model. The decision rules about the number of arms and runs are in `experiment-design.md`.

## 1. What an arm is, and what it can differ in

An arm is a **folder**: `treatment.yaml` plus the files it brings. The `agenttrial` command has no flag for any of this; you write the folder (copy the blueprint's `treatment-templates/model/` and edit it). The folder name and `name:` inside are the arm name. For the blueprint these are the levers:

| Lever | Where in the arm folder | Use it to test |
| --- | --- | --- |
| Context files | `files: [{from: context, to: prompts/context}]` and the files under `context/` | guides, rules, architecture notes, prompt or skill text |
| Model | `stages.<stage>.env.MODEL` | model A vs model B |
| Endpoint | `stages.<stage>.env.BASE_URL` | provider A vs provider B |
| Temperature, reasoning | `TEMPERATURE`, `REASONING_EFFORT` in the same `env` | sampling or reasoning effect |
| Prices | `PRICE_INPUT_UNCACHED`, `PRICE_INPUT_CACHED`, `PRICE_OUTPUT` (USD per 1M tokens) | a cost in the report; keep identical across arms |

`<stage>` is the name of the stage that talks to the model in this blueprint's flow (see its README); another flow names its own stage and settings. The key is never in the folder: the stage file lists the host variable it takes (`pass_env`), and you export it in the shell. `--max-rounds` is a flag of `run`; it may change on resume and must be disclosed. A stage's own budget (for example `MAX_TASK_TOKENS`) is part of its `run.env`, so it belongs to the arm. A treatment sets any stage value under `stages.<stage>.run`, and can also drop a key the stage would take (`pass_env: []`), as the stub arm does.

The suite itself never changes between arms. Anything about an arm (guide, model, prices) stays in its folder, outside the suite (or in the suite's `treatments/` folder if you want it shipped, which is not treatment in the suite's data). A different flow or stage change is also written in the treatment (see the schemas).

## 2. Preparing context for an arm

- **One concern per file** (for example `architecture.md`, `testing-rules.md`). It keeps ablations clean: an arm can drop one file.
- **Order matters.** The stage reads the folder in sorted order. Decide the names once and keep them (`01-architecture.md`, `02-testing.md`).
- **Text only, UTF-8.**
- **Size is a cost.** Every round pays for the context tokens. Tell the user roughly how many tokens each guide adds (about 4 characters per token); the cost is reported, not hidden.
- **No answers inside guides.** A guide gives general working rules, never hints about specific tasks or scenarios.
- **Store the arm folders outside the suite** (for example `arms/` beside it). They are copied into the experiment when the arm is created, so later edits never change a finished or running arm.
- **Control arm:** the same folder without the `files:` entry for context.
- Ask who writes the guide. If the user wants help drafting it, draft from what they say works for them; do not invent rules they did not state.

## 3. Choosing a provider and model

The blueprint's code stage speaks the **OpenAI-compatible chat completions API** with native function calling (six file tools). That covers OpenAI, DeepSeek, OpenRouter, Gemini's OpenAI-compatible endpoint, and local servers that speak the same API. Not supported by this blueprint: command-line coding agents, other API shapes (use a compatible gateway), streaming. A command-line agent would be a different stage. The free `stub` arm proves suites and dry runs; it is not for results.

Collect and confirm with the user:
- **Base URL** and the **name of the host variable** that holds the key (the user exports it as the name the stage file lists under `pass_env`). The variable must exist in the shell that runs the command. Never ask for the value.
- **Model name** exactly as the provider spells it. The stage records the served model; if it differs from the requested one, that goes in the write-up.
- **The same endpoint for all arms** unless the question is about providers.

Pricing: a cost needs all three `PRICE_...` values in the arm, with the **same values on every arm**. Without them the report shows `n/a`, never `$0`. Ask the user to read the prices from the provider's page and record the date in `EXPERIMENT.md`.

## 4. Fork: share a prefix or swap a treatment mid-stream

`--fork-from [<source_exp>/]<arm>[:<run_id>][@<task_id>]` starts a new run from another run's code after a finished task (same experiment or another). Use it only when the question is "what if the treatment changes at task N", or when a long shared prefix is expensive. The forked run does not include the inherited cost or the inherited tasks' behavior as its own. Say this plainly; it is a different question from two arms started from scratch.

## 5. Checklist before leaving step 4

- [ ] Each arm has a name (letters, digits, `.`, `_`, `-`) and a stated difference.
- [ ] Each arm folder has `treatment.yaml` (with `name` equal to the arm), and each context file is ordered, text-only, and stored outside the suite.
- [ ] Provider, base URL, key variable, and model are identical across arms (unless that is the variable).
- [ ] Prices recorded with a date, or `n/a` accepted explicitly.
- [ ] Limits and temperature decided once for all arms.
