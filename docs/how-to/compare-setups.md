# How to compare two setups

The point of an experiment is a fair comparison: the same tasks and the same hidden checks, with one thing changed. In `agenttrial` each setup is an **arm**. This page adds a second arm that gives the model a guide, and runs both.

## Before you start

You have a built experiment and a first arm. If not, follow [run an experiment](run-an-experiment.md) first. The examples use the experiment `py-01` and the arm `control` from that page.

## How arms stay fair

```
              one experiment (built once, frozen)
             /                                    \
   arm "control"                           arm "with-guide"
   model X                                 model X + guide.md
   run-01, run-02 ...                      run-01, run-02 ...
```

- Every arm runs on the same frozen copy of the suite and the blueprint. A new arm needs no new `build`.
- An arm is frozen the first time it runs. It can never change, so its results always match its folder.
- An arm can change stage settings, turn a stage off, and add files. It cannot add a stage or change their order: that is the blueprint's job.
- Each run gets its own workspace. Arms never share code.

## 1. Write the second arm

Copy the control arm and add the one change, here a guide placed where the agent reads its brief:

```
arms/with-guide/
  treatment.yaml
  context/guide.md        the guide the agent will find in its workspace
```

```yaml
kind: Treatment
version: v6
name: with-guide
spec:
  description: "Same model as control, plus a coding guide."
  stages:
    agent:
      run:
        env:
          MODEL: "my-model-name"
          BASE_URL: "https://api.my-provider.example/v1"
  files:
    - {from: context, to: prompts/context}
```

`files` copies `context/` from the arm folder into the workspace at `prompts/context`. The agent stage can read `prompts`, so it sees the guide. Which folders a stage reads, and which settings it takes, is in the blueprint's README.

## 2. Run it

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment py-01 \
  --arm with-guide \
  --treatment arms/with-guide \
  --yes
```

## 3. Compare

```bash
agenttrial report \
  --runs-root ~/runs \
  --experiment py-01
```

This writes a `REPORT.md` for every run. Put `runs/control/run-01/REPORT.md` and `runs/with-guide/run-01/REPORT.md` side by side: tries per task, tokens, cost, regressions.

## Run each arm more than once

One run is one sample. Models are not fully predictable, so run each arm a few times with a new run id:

```bash
agenttrial run \
  --runs-root ~/runs \
  --experiment py-01 \
  --arm control \
  --run-id run-02 \
  --yes
agenttrial run \
  --runs-root ~/runs \
  --experiment py-01 \
  --arm with-guide \
  --run-id run-02 \
  --yes
```

The arm is already frozen, so no `--treatment` is needed. Reports list every run on its own and never average them.

## Good practice

- **Change one thing** between arms. If two things differ, you cannot tell which one mattered.
- **Keep a control arm** with nothing extra.
- **Keep the suite neutral.** A guide, a model or a budget never goes in the suite; it goes in an arm.
- **A different idea is a new arm.** If you want to change an arm after it ran, give the new version a new name.

## Next

- [Read the results](read-the-results.md) honestly.
- [Fork a run](fork-a-run.md) to test a change from the middle of a run.
- [Files reference: treatment](../reference/files.md#treatment): everything an arm can change.
