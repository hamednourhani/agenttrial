# Blueprint: longitudinal Python

A ready-made flow for the most common experiment: an agent builds a Python program task by task, and after every task the same hidden scenarios are re-run, so you can see what each new task breaks.

It is the flow that 0.7.0 ran, written as data. Copy it, change the files, and you have your own. The stage programs in `programs/` are baked into the images, so after changing them run `docker/build.sh <your-blueprint-folder-name>` again; the flow, stage and environment files are read from your suite folder and need no rebuild.

The programs do not import `agenttrial`. They run inside images that hold only their own library (`requirements-agent.txt`, `requirements-checks.txt`), so a stage is independent of the runner.

## What is in it

| Folder | What it holds |
| --- | --- |
| `flows/default.yaml` | The order: a loop of `agent`, `smoke`, `gate` (until the gate passes or `max_rounds` is reached), then `metrics`. |
| `stages/` | One file per stage: the command, its environment variables, its timeout. |
| `environments/` | Where stages run: `agent-image` (network on, for the model provider) and `checks-image` (no network). |
| `treatment-templates/model/` | A treatment to copy for a model arm: model, endpoint, optional prices. |
| `tools/migrate_0x_suite.py` | A script that carries a 0.x suite folder over into this blueprint's suite layout. |
| `programs/` | The programs the stages run (`agent.py`, `smoke.py`, `gate.py`, `metrics.py`) and their library `lpy/` (the direct-API agent with six file tools, the stub agent, the smoke check, the black-box gate, the metrics, the feedback formatter and the scrubber). They are built into the images by `docker/build.sh`. |
| `requirements-*.txt` | The one pinned library each image installs. |

## Quick start

1. Build the images once: `docker/build.sh` (needs Docker and `uv`).
2. Start a suite from `examples/minimal` (copy it and change the tasks, hidden scenarios, brief and package name; see [writing a suite](../../docs/guides/suite-authoring.md)), or carry a 0.x suite over:
   `python blueprints/longitudinal-python/tools/migrate_0x_suite.py <old-suite> --out my-suite --name my-suite`
3. Check it: `agenttrial validate my-suite`
4. Try it for free with the `stub` arm, then run with a model (an arm folder from `treatment-templates/`): see [the quick start](../../docs/guides/quickstart.md), which uses this blueprint end to end.

## The settings of each stage

`agenttrial` has no flag for any of these: they are the `run.env` of the stage files, and a treatment (an arm folder) changes them for one arm under `stages.<stage>.run.env`. Names are exact.

| Stage | Setting | Meaning |
| --- | --- | --- |
| `agent` | `AGENT` | `direct_api` (a model) or `stub` (replay a script) |
| `agent` | `MODEL`, `BASE_URL` | the model name and the OpenAI-compatible endpoint (required for `direct_api`) |
| `agent` | `TEMPERATURE`, `REASONING_EFFORT` | sampling and reasoning level (empty means the provider default) |
| `agent` | `PRICE_INPUT_UNCACHED`, `PRICE_INPUT_CACHED`, `PRICE_OUTPUT` | USD per 1M tokens; all three give a cost in the report, otherwise `n/a` |
| `agent` | `MAX_RESPONSE_TOKENS`, `STEP_CAP`, `REQUEST_TIMEOUT`, `PROVIDER_RETRIES` | per-turn limits |
| `agent` | `STUB_SCRIPT` | the script file for `AGENT=stub`, relative to the workspace |
| `agent` | host variable `AGENT_API_KEY` | the key; listed under `run.pass_env`, so export it in your shell (the stub treatment sets `pass_env: []` and needs none) |
| `smoke`, `gate` | `PACKAGE`, `TARGET`, `TIMEOUT_SECONDS` | which package and factory to check |
| `smoke` | `EXPECT_METHOD` | a method the built object must have |
| `gate` | `INVARIANT_HOOK` | an optional `file.py:function` run after the scenarios |

Context for an arm: put files in the arm folder and list them under `files:` in its `treatment.yaml` (`{from: context, to: prompts/context}`); the agent reads `prompts/`.

## What you can change (advanced)

- **More or fewer rounds:** `max_rounds` in `flows/default.yaml`, or `--max-rounds` on a run (the loop is the runner's own mechanism, so this one is a flag).
- **Another language:** replace the `smoke`, `gate` and `metrics` stage files and the checks image; the flow does not change.
- **Add a judge or any other stage:** add a stage file and list it in the flow (or in a treatment, to test it as an arm).
- **Token budget per task:** `MAX_TASK_TOKENS` in the agent stage's `env` (set to 20 million in the stage file; a treatment may change it). The agent stage counts its own use across rounds. When the budget is used up, a round ends with a `fail` and no model call, and the loop runs out its rounds. The runner itself has no token limit.
- **Your own blueprint:** copy this folder, change the files, build your images, and say how to get them in each environment's `how_to_get`. `agenttrial` needs nothing else from you; it never learns the stage names.
