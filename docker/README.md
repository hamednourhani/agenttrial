# Docker images for stages

One folder per image. Each image holds one library, pinned in the blueprint (`requirements-agent.txt`, `requirements-checks.txt`), plus the stage programs of a blueprint (`blueprints/<name>/programs`). The images do not contain the `agenttrial` package: a stage program is independent of the runner.

| Image | Folder | Used by stages | Network |
| --- | --- | --- | --- |
| `agenttrial-stage-agent:dev` | `agent/` | `agent` (the model talks to the provider) | on, for this stage only |
| `agenttrial-stage-checks:dev` | `checks/` | `smoke`, `gate`, `metrics` | none |

Build both: `docker/build.sh` (needs `uv` and a running Docker engine). It prints the image ids; the experiment freezes the id, so a rebuilt image is a different arm.

Why two images: the agent needs the network and a key; the checks run the agent's code and must have neither.
