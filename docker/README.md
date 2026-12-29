# Docker images for stages

One folder per image. Each image holds the `agenttrial` wheel built from this checkout plus the stage programs of a blueprint (`blueprints/<name>/programs`).

| Image | Folder | Used by stages | Network |
| --- | --- | --- | --- |
| `agenttrial-stage-agent:dev` | `agent/` | `agent` (the model talks to the provider) | on, for this stage only |
| `agenttrial-stage-checks:dev` | `checks/` | `smoke`, `gate`, `metrics` | none |

Build both: `docker/build.sh` (needs `uv` and a running Docker engine). It prints the image ids; the experiment freezes the id, so a rebuilt image is a different arm.

Why two images: the agent needs the network and a key; the checks run the agent's code and must have neither.
