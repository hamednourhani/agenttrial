# starter

A **dummy blueprint** that ships with the tool so you can run something right away: no Docker, no model, no key, no other repository. It proves the machinery (build, run, loop, resume); it is not a real experiment.

Real blueprints (Python, Go, Java, TypeScript, and more to come) are in the catalog repository **agenttrial-blueprints**. Use that catalog to run your own suites, and look at the **agenttrial-suites** repository for example suites.

## The flow

```
for each task:

  +---------- loop: up to 3 tries, ends when both pass      ----------+
  |                                                                       |
  |   agent ------------------------> gate -----+                         |
  |     ^   (stub: writes the answer      (every answer so far must      |
  |     |    its script lists)             equal the hidden expected one) |
  |     |                                       | fail: feedback goes back |
  |     +---------------------------------------+ to the agent next try  |
  +-----------------------------------------------------------------------+
```

## The stages

| Stage | Environment | Reads | Writes | What it does |
| --- | --- | --- | --- | --- |
| `agent` | `local` (host) | the task, the brief, the feedback, the arm's script | `code`, `agent-state` | Writes the answer its script lists for this task and try. No model. |
| `gate` | `local` (host) | `code`, `checks` | `feedback/gate` | Compares every answer so far with the hidden expected answers. If it does not pass, the loop starts its next try. |

The `local` environment is the **host**: it runs on your machine and enforces nothing (the plan says so). Use a container environment for any stage that runs a model or code you do not trust.

## What is in this folder

```
blueprint.yaml   name, what it does, and what a suite must supply (`needs`: prompts, checks)
flows/           the flow above
stages/          one file per stage
environments/    where stages run (`local` = the host)
programs/        the two small programs the stages run (they use the standard library only)
```

## Use it

There is a tiny suite for it in `examples/starter` (two tasks, two arms: `stub` finishes, `wrong` stalls on purpose):

```
agenttrial build \
  --suite examples/starter \
  --blueprint blueprints/starter \
  --runs-root <runs folder> \
  --experiment try-01
agenttrial run \
  --runs-root <runs folder> \
  --experiment try-01 \
  --arm stub \
  --yes
```

`build` checks the suite against the blueprint, freezes a snapshot of both and checks your machine; it is done once per experiment. `run` then runs an arm; the first run of an arm freezes its folder (here the suite ships both arms).

## Extend it

- **Add a stage:** add `stages/<name>.yaml`, list it in `flows/default.yaml` with the folders it may read and write, and give it an environment. An arm can turn a stage off, but it cannot add one: stages belong to the flow.
- **Make it real:** copy this folder under a new name, point its stages at a container environment (`type: container`, with a `build:` Dockerfile) and your own programs. The `agenttrial-blueprints` catalog has full examples.
