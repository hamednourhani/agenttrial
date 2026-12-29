# Blueprint: longitudinal Python

A ready-made flow for the most common experiment: an agent builds a Python program task by task, and after every task the same hidden scenarios are re-run, so you can see what each new task breaks.

It is the flow that 0.7.0 ran, written as data. Copy it, change the files, and you have your own. The stage programs in `programs/` are baked into the images, so after changing them run `docker/build.sh <your-blueprint-folder-name>` again; the flow, stage and environment files are read from your suite folder and need no rebuild.

## What is in it

| Folder | What it holds |
| --- | --- |
| `flows/default.yaml` | The order: a loop of `agent`, `smoke`, `gate` (until the gate passes or `max_rounds` is reached), then `metrics`. |
| `stages/` | One file per stage: the command, its environment variables, its timeout. |
| `environments/` | Where stages run: `agent-image` (network on, for the model provider) and `checks-image` (no network). |
| `programs/` | The programs the stages run (`agent.py`, `smoke.py`, `gate.py`, `metrics.py`). They are built into the images by `docker/build.sh`. |

## Quick start

1. Build the images once: `docker/build.sh` (needs Docker and `uv`).
2. Turn an existing 0.7.0 suite (for example `examples/minimal-v1`) into a flow suite:
   `python -m agenttrial.flowio migrate-suite <old-suite> --blueprint blueprints/longitudinal-python --out my-suite --name my-suite`
3. Check it: `python -m agenttrial.flowio validate my-suite`
4. Try it for free with the stub agent, then run with a model: see [the quick start](../../docs/v1/guides/quickstart.md), which uses this blueprint end to end.

## What you can change (advanced)

- **More or fewer rounds:** `max_rounds` in `flows/default.yaml`, or `--max-rounds` on a run.
- **Another language:** replace the `smoke`, `gate` and `metrics` stage files and the checks image; the flow does not change.
- **Add a judge or any other stage:** add a stage file and list it in the flow (or in a treatment, to test it as an arm).
- **Token limit per task:** `limits.task_tokens` in the flow, or `--max-task-tokens`.
