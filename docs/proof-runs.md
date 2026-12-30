# Proof runs

What was run on the flow runner, so you can repeat it. Results are kept outside every repository.

**When:** the runs below were made before the four ready-made blueprints moved the smoke check into its own inner loop ([how loops work](concepts/loops.md#the-ready-made-blueprints)). After that change, the Python blueprint was run again for free (stub arm, real containers, 2 of 2 tasks passed); the other three are covered by their tests, not yet by a new container run, and no real model was run again.

## Free (stub agent, real containers)

| Suite (migrated copy) | What ran | Result |
| --- | --- | --- |
| `karvian-facts-v1` | the reference code through the full flow | passed |
| `codebase-decay-b2b-retail-py-compact-v1` | last task with the reference code | passed |
| `codebase-decay-b2b-retail-py-v1` | last task with the reference code | passed |

The reference code only passes the last task's cumulative gate (earlier tasks changed behavior later), so the free proof runs the last task alone.

## Real model (deepseek-flash, `direct_api`)

| Suite | Tasks | Tries | Cost (USD) |
| --- | --- | --- | --- |
| `karvian-facts-v1` | task_01 | 2 (the gate feedback was used) | 0.0013 |
| `codebase-decay-b2b-retail-py-compact-v1` | task_01, task_02 | 1 and 1 | 0.0248 |
| `codebase-decay-b2b-retail-py-v1` | task_01, task_02 | 1 and 1 | 0.0108 |

About 0.04 USD in total, plus a second pass after the final cutover (first task only, one run per suite, about 0.02 USD) that gave the same outcomes: the first task passed in 2, 1 and 1 tries. The karvian run was repeated once more with the final images, as the one that needs a second try (the conversation is continued through the code stage's public `conversation()` API). One run each, so these show that the new runner works, not how good the model is.

## Other languages (example suites of the blueprints catalog, 2 tasks each)

| Blueprint | Free (stub arm, real containers) | Real model (deepseek-flash) | Cost (USD) |
| --- | --- | --- | --- |
| `typescript-dev-one-gate` | 2 of 2 tasks passed | 2 of 2 tasks passed, 1 try each | 0.0051 |
| `go-dev-one-gate` | 2 of 2 tasks passed | 2 of 2 tasks passed, 1 try each | 0.0053 |
| `java-dev-one-gate` (Gradle) | 2 of 2 tasks passed | 2 of 2 tasks passed, 1 try each | 0.0080 |

The first Go stub run stalled for a real reason: the checks container mounts `/tmp` as `noexec`, so the binary the build produced could not start. That is why a container environment can set `tmp_exec: true` (the Go checks image does). One run each, tiny tasks: this shows the three blueprints work end to end, not how good the model is. These runs used the final command line (the arm is a treatment folder, the key is exported as the name the stage lists under `pass_env`).

## Repeat

```bash
export AGENT_API_KEY="$DEEPSEEK_API_KEY"
# arms/flash/treatment.yaml sets MODEL, BASE_URL and the PRICE_* values (see the blueprint's treatment template)
agenttrial build \
  --suite <suites>/karvian-facts-v1 \
  --blueprint <blueprints>/python-dev-one-gate \
  --runs-root ~/runs \
  --experiment karvian
agenttrial run \
  --runs-root ~/runs \
  --experiment karvian \
  --arm flash \
  --treatment arms/flash \
  --yes
```
