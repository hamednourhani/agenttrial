# How loops work

A flow lists stages in order. A **loop** is a group of stages that repeats until everything in it passes. A loop can hold other loops. This page shows what happens in the good case and in the bad case, with one loop, one loop inside another, and two loops inside each other.

Words: a **task** is one task of the suite (`task_01`, `task_02`, ...). A **try** is one go through a loop's stages. The first try is try 1; every later one is a retry. An **attempt** is one execution of one stage, and a stage is only run again as a new attempt after a crash or a timeout (the stage file's `retry`).

## The rules

1. Stages run in order. A stage that ends in `pass` lets the loop go on.
2. A stage that does not pass (`fail`) sends **its own loop back to the start**. The next try begins, and the stages after the failed one do **not** run in this try.
3. A loop that has passed in every stage is finished. The flow goes on with whatever follows the loop.
4. A loop has its own `max_tries`; a loop that leaves it out gets the default, 10. If a loop uses up its tries:
   - when it is inside another loop, it **fails that loop**, which starts its next try (the inner loop starts again from try 1);
   - when it is the outermost loop, the **task stalls** and the run stops (exit 6).
5. A stage that ends in `error` (the machinery broke, not the work) stops the run at once (exit 7, an infrastructure error, resumable).
6. A stage an arm has turned off is `skipped` and counts as passed.
7. The runner reads only the status of each stage. It does not read what is inside a result, and it knows no stage by name.

## One loop

```yaml
task:
  - stage: intake              # before the loop: runs once per task
  - loop:
      max_tries: 3
      stages:
        - stage: agent
        - stage: smoke
        - stage: gate
  - stage: metrics             # after the loop: runs once per task
```

### Good case: everything passes in try 1

```
task_01
  intake
  loop (try 1):  agent -> smoke -> gate        all pass, the loop is finished
  metrics
task_01 is done; its code is saved; task_02 starts the same way with 3 fresh tries
```

### Bad case: failures inside the loop

```
task_01
  intake
  loop try 1:  agent -> smoke(FAIL)             gate does not run in this try
  loop try 2:  agent -> smoke -> gate(FAIL)
  loop try 3:  agent -> smoke -> gate           all pass, the loop is finished
  metrics
task_01 is done; task_02 starts
```

Each try starts again at `agent`, and the agent reads the feedback that `smoke` and `gate` wrote in the earlier try.

### Worst case: the tries run out

```
task_01
  intake
  loop try 1:  agent -> smoke -> gate(FAIL)
  loop try 2:  agent -> smoke -> gate(FAIL)
  loop try 3:  agent -> smoke -> gate(FAIL)     max_tries (3) is used up
  STALLED       metrics does not run; task_02 does not start; exit 6
```

Run the same command again to resume. `task_01` starts again from its beginning with 3 fresh tries; the old results are kept under `results/stalled/`.

## A loop inside a loop

Say the agent writes the code, a judge reviews it, and then a bug-fix stage and the gate repeat until the gate passes. The fix and the gate repeat on their own, without going back to the agent.

```yaml
task:
  - stage: intake
  - loop:                       # loop A (outer)
      max_tries: 3
      stages:
        - stage: agent
        - stage: judge
        - loop:                 # loop C (inner)
            max_tries: 3
            stages:
              - stage: bugfix
              - stage: gate
        - stage: docs           # after the inner loop, still inside A
  - stage: metrics
```

### Good case: the gate fails twice, the inner loop passes on its third try

```
task_01
  intake
  A try 1:
    agent -> judge
    C try 1:  bugfix -> gate(FAIL)
    C try 2:  bugfix -> gate(FAIL)
    C try 3:  bugfix -> gate(pass)       the inner loop C is finished
    docs                                 A goes on: everything passed, A is finished
  metrics
task_01 is done; task_02 starts (A and C start from try 1 again)
```

A failure in `gate` repeated only `bugfix` and `gate`. The agent and the judge ran once.

### A failure before the inner loop

```
  A try 1:  agent -> judge(FAIL)           bugfix, gate and docs do not run
  A try 2:  agent -> judge -> C try 1: bugfix -> gate(pass) -> docs
```

The judge belongs to A, so A goes back to its start, to `agent`.

### A failure after the inner loop

```
  A try 1:  agent -> judge -> C(bugfix -> gate, passes) -> docs(FAIL)
  A try 2:  agent -> judge -> C try 1 (a fresh start of C) -> docs
```

`docs` belongs to A, so A starts its next try. C starts again from its try 1, because a loop always starts fresh when the loop around it starts a try.

### Bad case: the inner loop runs out of tries

```
  A try 1:  agent -> judge
            C try 1: bugfix -> gate(FAIL)
            C try 2: bugfix -> gate(FAIL)
            C try 3: bugfix -> gate(FAIL)    C used up its 3 tries: A's try 1 has failed
  A try 2:  agent -> judge                   the agent sees the gate's feedback
            C try 1: bugfix -> gate(pass)    C starts fresh from try 1
            docs
  metrics
```

`docs` did not run in A's try 1, because C failed before it.

### Worst case: everything runs out

```
  A try 1:  agent -> judge -> C try 1..3 all fail
  A try 2:  agent -> judge -> C try 1..3 all fail
  A try 3:  agent -> judge -> C try 1..3 all fail      A used up its 3 tries
  STALLED   docs and metrics do not run; the next task does not start; exit 6
```

That is up to 3 x 3 = 9 runs of `bugfix` and `gate`. Choose the limits with that in mind.

## Two loops inside each other (three levels)

```yaml
task:
  - stage: intake
  - loop:                          # A
      max_tries: 3
      stages:
        - stage: agent
        - loop:                    # B, inside A
            max_tries: 3
            stages:
              - stage: fix
              - loop:              # C, inside B
                  max_tries: 3
                  stages:
                    - stage: build
                    - stage: gate
              - stage: review
        - stage: docs
  - stage: metrics
```

Each stage sends back only the loop it is directly in:

| A stage fails | The loop that goes back | It restarts at |
| --- | --- | --- |
| `build` or `gate` | C | `build` |
| `fix` or `review` | B | `fix` |
| `agent` or `docs` | A | `agent` |

A loop that runs out of tries fails the loop directly around it: C running out is a failed try of B, and B running out is a failed try of A.

### One path through it

```
task_01
  intake
  A try 1
    agent
    B try 1
      fix
      C try 1:  build(FAIL)
      C try 2:  build -> gate(FAIL)
      C try 3:  build -> gate(pass)       C is finished
      review(FAIL)                        a stage of B failed: B's try 1 has failed
    B try 2                               C starts again from try 1
      fix
      C try 1:  build -> gate(pass)       C is finished
      review(pass)                        B is finished
    docs(pass)                            A is finished
  metrics
task_01 is done; task_02 starts with A, B and C all at try 0
```

If `gate` kept failing, C would run out after 3 tries and fail B's try; B would start its next try with a fresh C. If B ran out, A would start its next try with a fresh B and a fresh C. If A ran out, the task stalls.

## The ready-made blueprints

The four `*-dev-one-gate` blueprints put the smoke check in its own small loop, so a smoke fix does not use one of the task's tries:

```yaml
task:
  - loop:                       # A: up to 10 tries; done when B and the gate pass
      max_tries: 10
      stages:
        - loop:                 # B: the first turn and 3 smoke retries
            max_tries: 4
            stages:
              - stage: agent
              - stage: smoke
        - stage: gate
  - stage: metrics
```

```
A try 1:  B try 1: agent -> smoke FAIL
          B try 2: agent -> smoke ok          the agent got the smoke message
          gate FAIL                           1 of A's 10 tries used
A try 2:  B try 1: agent -> smoke ok
          gate ok                             done; metrics; the next task starts
```

If smoke fails 4 times, B has run out and A's try fails without running the gate; A starts its next try, and B starts from try 1 again. (Upgrading from 0.7: there, the gate still ran after the smoke retries had failed. That is the one difference.)

## After the loops, and the next task

- The stages after the loops (`metrics` above) run once, after the outermost loop has passed.
- When the last stage of the task is done, the task's code is saved (a git commit of the folders the stages write). That saved state is where the **next task starts**.
- The next task starts with every loop at try 0, so it gets all its tries again.
- A stalled task is **not** saved. The next run resumes by restoring the folders to how they were when the stalled task began.

## How the stages pass data to each other

A stage writes a folder; another stage lists that folder in its `read` list. Inside a loop, a stage can read what a stage later in the same outermost loop wrote in its **previous** try. That is how the agent sees the gate's feedback.

```
agent  read: [task.md, feedback]    write: [code]
gate   read: [code, checks]         write: [feedback/gate]
```

Rule for a stage that gives feedback: replace your whole feedback folder on every run, and leave it empty when you pass. Then a stage never reads an old failure after the problem was fixed. The runner does not do this for you; it never looks inside the folders.

## Limits to know

- A failure always goes back to the **start of its own loop**. It cannot jump to a stage of your choice. If you need a different route, put those stages in their own loop.
- Every loop counts its own tries, so a smoke fail in the same loop as the gate uses one of that loop's tries. To give smoke its own count, put `agent` and `smoke` in an inner loop with its own `max_tries`.
- **Default.** A loop that leaves `max_tries` out gets 10 tries. A `max_tries` written on the loop always wins over the default. Order, strongest first: `--max-tries` on `run`, then the loop's own `max_tries`, then the default of 10.
- `--max-tries N` on `run` replaces the `max_tries` of **every** loop in the flow (use `--max-tries 1` to give each loop one try).
- Only turning a stage **off** is possible in an arm, not adding or moving one ([ADR-0024](../adr/0024-suites-name-a-blueprint-and-build-comes-before-run.md)).
- The report counts the tries of the outermost loop. Every stage's own tries are in `results/record.jsonl` and in the `try-<n>` folders.

Design record: [ADR-0022](../adr/0022-loops-deciding-stage-and-stalls.md).
