# `docker/build.sh`

A blueprint lists its stage images itself: `blueprints/<name>/images/<image>/` holds a `Dockerfile` and a `tag` file (the image name). `docker/build.sh <name>` builds them all from a clean context made of the blueprint's `programs/` and `requirements-*.txt`, and prints the image ids. The experiment freezes the id, so a rebuilt image is a different arm. Without Docker and this script you can do the same by hand: copy those files into a folder and run `docker build -f <Dockerfile> -t <tag> <folder>`.

| Blueprint | Images |
| --- | --- |
| `longitudinal-python` | `agenttrial-stage-agent:dev` (a model talks to the provider; network on for this stage only), `agenttrial-stage-checks:dev` (smoke, gate, metrics; no network) |
| `longitudinal-typescript`, `longitudinal-go`, `longitudinal-java` | one checks image each (`agenttrial-stage-<language>-checks:dev`). They reuse the agent image of `longitudinal-python`, so build that one first. |

The images do not contain the `agenttrial` package: a stage program is independent of the runner. Why two kinds of image: the agent needs the network and a key; the checks run the agent's code and must have neither.
