# What exists: the blueprints, in plain words

The catalog is the `agenttrial-blueprints` repository (folders `blueprints/<family>/<name>/`, each with a README that has its flow picture). The dummy `blueprints/starter` ships with the tool. **All of them are examples to start from.** Nothing requires using one as it is; copy and change it, or make a new one.

## The shipped ones

| Blueprint | Where | What it does | Needs from the suite | Runs |
| --- | --- | --- | --- | --- |
| `starter` | the tool's `blueprints/` | A stub "agent" replays scripted answers and a gate compares them with the hidden answers. No model, no Docker, no key. Only for trying the tool. | prompts, checks | on the host |
| `python-dev-one-gate` | catalog | A model builds a Python package task by task; after every task the same hidden scenarios re-run on the whole program, so you see what each new task breaks. | prompts, checks, settings | containers |
| `go-dev-one-gate` | catalog | The same for a Go command-line program (JSON lines in, JSON lines out). | prompts, checks, settings | containers |
| `java-dev-one-gate` | catalog | The same for a Java (Gradle) program. | prompts, checks, settings | containers |
| `typescript-dev-one-gate` | catalog | The same for a TypeScript program. | prompts, checks, settings | containers |

The four `*-dev-one-gate` blueprints share one flow. "One gate" means one black-box check decides when a task is done.

## The flow of the four, in plain words (use this picture when you explain)

```
for each task in the list:

  try the task (up to 10 tries):
     the AI writes or fixes the code
     a quick build check runs        -> if it fails, the AI gets the message and fixes it
                                        right away (up to 3 more turns; these do not use
                                        one of the 10 tries)
     the hidden tests run on the whole program so far
                                     -> if any fail, the AI gets the feedback and the next
                                        try starts
  tests pass: the task is done, the code is saved, the next task starts
  the 10 tries run out: the run stops ("stalled") and can be resumed

after the tries: a small stage counts files and lines (it never decides anything)
```

The report then shows, per task: tries, how it ended, the number of build checks (`smoke_checks`), earlier-task tests that broke (`regressions`), and what the model used (steps, tokens, cost).

What to tell the user it needs: the public brief the AI reads, the hidden tests (the AI never sees them), and a small settings file naming the program under test (package or build and run commands). The suite-design skill writes these.

## Which one fits

| The user wants | Propose |
| --- | --- |
| to try the tool, free | `starter` |
| an AI to build a Python program task by task, and see what breaks | `python-dev-one-gate` |
| the same in Go, Java or TypeScript | the matching `*-dev-one-gate` |
| the same with a review stage, other limits, a different build command | a copy of the closest one, changed (`references/adjusting-a-blueprint.md`) |
| another language, or a different kind of work (writing, questions, data) | a copy of the closest one with new programs and an image, or a new one (`references/creating-a-blueprint.md`) |
| questions with one exact answer per question | the Python blueprint, with a system that returns the answer (see the fit note in suite-design) |

If the user knows nothing: take what they want to run, pick the row, and say "this is what I suggest for what you described".

## How to explain a blueprint (not the code)

1. One sentence: what runs, for example "an AI builds a Go program one task at a time and hidden tests check it after each task".
2. The picture above, with the numbers of this blueprint.
3. The stages as a short list: name, what it does, what it can see (the AI never sees the hidden tests).
4. What happens on a failure: which loop repeats, how many tries, what happens when they run out.
5. What it needs from the suite, what it costs (each try is one more model call; the loops multiply), and what the report shows.

Do not paste YAML or program code unless the user asks. Offer the README for detail.

## Getting the catalog

If there is no nearby checkout, clone the public repository once (ask where to put it) and read the READMEs there. Do not copy blueprints into the tool's repository.
