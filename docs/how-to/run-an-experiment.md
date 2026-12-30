# How to run an experiment

This page runs a real experiment: a model builds a small Python program task by task, and hidden checks test it after every task. It uses a ready-made blueprint and its example suite. It costs a little money (one model call per agent step); step 3 shows how to try everything for free first.

## Before you start

- `agenttrial` is installed: see [install](../start/install.md).
- Docker is running (`docker info` works). The stages run in containers.
- You have the blueprints repository: `git clone https://github.com/hamednourhani/agenttrial-blueprints.git`.
- You have an API key for a model behind an OpenAI-compatible endpoint (most providers offer one).
- New to the tool? Do the free [quick start](../start/quickstart.md) first. It shows the same steps with no cost.

The commands below run from the folder that contains your clone of `agenttrial-blueprints`. They use two folders in it: the blueprint `agenttrial-blueprints/blueprints/longitudinal/python-dev-one-gate`, and a suite for it, `agenttrial-blueprints/examples/python-dev-one-gate`.

## 1. Read the blueprint

Open `agenttrial-blueprints/blueprints/longitudinal/python-dev-one-gate/README.md`. It shows the flow (agent, smoke check, gate, metrics), what each stage reads and writes, and which settings an arm can change. You do not need to change the blueprint to run it.

## 2. Build the experiment

```bash
agenttrial build \
  --suite agenttrial-blueprints/examples/python-dev-one-gate \
  --blueprint agenttrial-blueprints/blueprints/longitudinal/python-dev-one-gate \
  --runs-root ~/runs \
  --experiment py-01
```

`build` checks the suite against the blueprint, freezes a copy of both under `~/runs/py-01/snapshot/`, builds the Docker images of every stage, and checks your machine. The first time, the images take a few minutes. It ends with the `run` command to use next.

If a step fails, it says which one and why. Fix the problem and run the same `build` again: it continues where it stopped.

## 3. Try it for free first

The example suite ships a `stub` arm: a fake agent that replays fixed answers. No model, no key.

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment py-01 \
  --arm stub \
  --yes
```

If this ends with `done`, the images, the checks and your machine all work.

## 4. Make an arm for your model

An **arm** is a folder with a `treatment.yaml`: it says what is different in this run. The blueprint has a template for a model arm:

```bash
cp -r \
  agenttrial-blueprints/blueprints/longitudinal/python-dev-one-gate/treatment-templates/model \
  arms/control
```

Edit `arms/control/treatment.yaml`: set `name` to `control` (it must equal the arm name), and fill in the model and the endpoint.

```yaml
kind: Treatment
version: v6
name: control
spec:
  description: "My model, no extra context."
  stages:
    agent:
      run:
        env:
          MODEL: "my-model-name"
          BASE_URL: "https://api.my-provider.example/v1"
          PRICE_INPUT_UNCACHED: "0.15"   # optional, per million tokens:
          PRICE_INPUT_CACHED: "0.003"    # set all three to see a cost
          PRICE_OUTPUT: "0.6"            # in the report
```

## 5. Give the key to the stage

The agent stage reads the key from a variable named `AGENT_API_KEY`. Set it in your shell:

```bash
export AGENT_API_KEY="..."
```

The value stays in your shell. It is passed to the container by name, never written to a file or a command line, and anything that looks like it is hidden in the saved results.

## 6. Run one task first

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment py-01 \
  --arm control \
  --treatment arms/control \
  --tasks task_01..task_01
```

Without `--yes`, `run` shows the plan and asks before anything starts. Read it: the agent stage must not be able to read `checks`. After you confirm, the arm is frozen: its folder is copied into the experiment and never changes.

`--tasks task_01..task_01` runs only the first task, a cheap first look.

## 7. Run the rest

Run the same command without `--tasks`. The `--treatment` folder is only needed the first time:

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment py-01 \
  --arm control \
  --yes
```

Finished tasks are never run again. If the run stops (exit 6 or 7), the same command continues it: see [resume a run](resume-a-run.md).

## 8. Read the result

```bash
agenttrial report \
  --runs-root ~/runs \
  --experiment py-01
```

Open `~/runs/py-01/runs/control/run-01/REPORT.md`. Each task has a row: the tries it needed, how the last stage ended, and the numbers the stages reported (tokens, cost, the gate's regressions). The code the model wrote is in `~/runs/py-01/code/control/run-01/`. See [read the results](read-the-results.md).

## Keep the cost under control

- Always run the free `stub` arm first (step 3).
- Start with `--tasks task_01..task_01`.
- The agent stage stops spending at `MAX_TASK_TOKENS` per task (20 million by default). An arm can lower it under `stages.agent.run.env`.
- `--max-tries 3` lowers the number of tries per task (each try is a new round of model calls). `--max-tries` replaces the limit of **every** loop, inner ones too. With the ready-made blueprints (an inner loop of 4 and an outer loop of 10), `--max-tries 3` allows at most 3 x 3 = 9 agent turns per task, and `--max-tries 12` allows up to 12 x 12 = 144.

## Next

- [Compare two setups](compare-setups.md): add a second arm, for example the same model with a guide.
- [Fork a run](fork-a-run.md): start a new run from the code of an earlier one.
- [Command reference](../reference/cli.md): every flag, with examples.
