# Install

This page gets `agenttrial` onto your machine and checks that it works. It takes a few minutes.

## What you need

| You need | Why | Check it with |
| --- | --- | --- |
| Python 3.11 or newer | `agenttrial` is a Python program | `python3 --version` |
| git | the runner saves a snapshot of the work after every step | `git --version` |
| Docker (or Podman) | only for blueprints that run stages in containers (all the ready-made ones do). The free quick start does not need it. | `docker info` |

## Install the command

Pick one way.

**With pip:**

```bash
pip install agenttrial
```

**With uv** (installs it as a tool, in its own environment):

```bash
uv tool install agenttrial
```

**From a clone** (to try the examples in this repository, or to change the tool):

```bash
git clone https://github.com/hamednourhani/agenttrial.git
cd agenttrial
uv sync
```

`uv sync` puts the command in the clone's own environment. Activate it once per terminal, and every page of these docs works as written:

```bash
source .venv/bin/activate
```

Or skip activating and put `uv run` in front of a command: `uv run agenttrial --help`.

## Check that it works

```bash
agenttrial --help
```

It lists the six commands: `validate`, `inspect`, `build`, `run`, `status`, `report`. `agenttrial --version` prints the version.

## Get blueprints (for real experiments)

The tool does not ship ready-made experiments. A **blueprint** holds how one kind of experiment runs (its stages, their programs and images). The ready-made ones (Python, Go, Java, TypeScript) are in a separate repository:

```bash
git clone https://github.com/hamednourhani/agenttrial-blueprints.git
```

Each blueprint is a folder with a `blueprint.yaml`, for example `agenttrial-blueprints/blueprints/longitudinal/python-dev-one-gate`. Its `README.md` says what it does and what it needs. Next to them, `agenttrial-blueprints/examples/` has a small suite for each one.

For the quick start you do not need them: this repository has a tiny dummy blueprint, `blueprints/starter`.

## Next

- [Quick start](quickstart.md): a free first run in five minutes.
- [Run an experiment](../how-to/run-an-experiment.md): a real run with a model.
- Something went wrong? [Exit codes](../reference/cli.md#exit-codes) say what kind of problem it was.
