# Blueprint: longitudinal TypeScript

The same experiment as [`longitudinal-python`](../longitudinal-python/README.md), for an agent that writes a **TypeScript** program: it builds the program task by task, and after every task the same hidden scenarios are re-run against the whole program. The program is a command-line tool that reads one JSON request per line on standard input and writes one JSON response per line on standard output (the scenario files are the same for every language).

Toolchain in the checks image: Node.js 24 (types are stripped, so no build step; the build command only checks that the file parses). Base image `node:24-slim` plus Python 3, which runs the stage programs.

## What is in it

| Folder | What it holds |
| --- | --- |
| `flows/default.yaml`, `stages/agent.yaml`, `environments/agent-image.yaml` | Identical to the Python blueprint: a loop of `agent`, `smoke`, `gate`, then `metrics`. The agent stage is language-neutral (it edits files), so this blueprint **reuses the agent image** of `longitudinal-python`. |
| `stages/smoke.yaml`, `stages/gate.yaml` | Run `programs/check.py`. The language is only these settings: `BUILD_COMMAND` (how to build) and `RUN_COMMAND` (how to start the built program). |
| `stages/metrics.yaml` | File and line counts. Never gates. |
| `environments/checks-image.yaml` | The toolchain image, with no network. `tmp_exec: true` lets the checks run a binary they just built in the temporary folder. |
| `programs/` | `check.py` (build, then drive the program with the hidden scenarios) and `metrics.py`. Standard library only; the same two files in every language blueprint, kept identical by a test. |
| `images/checks/` | The `Dockerfile` and the image `tag`. |
| `treatment-templates/model/` | A treatment to copy for a model arm. |

The code stage's folder is the project root: the build runs in a copy of `code/`, so nothing the build writes reaches the agent's workspace.

## Use it

1. Build the images once: `docker/build.sh longitudinal-python` (the agent image) and `docker/build.sh longitudinal-typescript` (this checks image).
2. Start from [`examples/minimal-typescript`](../../examples/minimal-typescript/README.md): copy it, then change the tasks, the hidden scenarios, the brief and, if your layout differs, `BUILD_COMMAND` and `RUN_COMMAND`.
3. `agenttrial validate <suite>`, then run it free with the suite's `stub` arm, then with a model arm (see the [quick start](../../docs/guides/quickstart.md)).

Settings of the checks stages (a treatment can override them under `stages.<stage>.env`): `BUILD_COMMAND`, `RUN_COMMAND` (gate only), `TIMEOUT_SECONDS` (whole stage), `STEP_TIMEOUT_SECONDS` (one reply, gate only). The agent stage has the settings listed in the Python blueprint's README.
