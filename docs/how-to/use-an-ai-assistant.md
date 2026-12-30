# How to use an AI assistant with agenttrial

This repository has three **skills**: step-by-step instructions written for an AI coding assistant. They are plain Markdown, so any assistant that can read files and run commands can follow them. With them, you describe what you want to find out, and the assistant does the work and asks only what it must.

## The three skills

| Skill | What it does for you | It asks you |
| --- | --- | --- |
| [`suite-design`](../../.claude/skills/suite-design/SKILL.md) | turns an idea into a suite, proves for free that its checks can pass and fail, and writes an experiment plan | your goal; the model and provider if it cannot find them; where to keep the suite and the results |
| [`blueprint-design`](../../.claude/skills/blueprint-design/SKILL.md) | picks a ready-made blueprint for you, shows its flow in a picture and says why; adapts a copy or helps create a new one | whether you accept it, want to know more, or want your own |
| [`run-experiment`](../../.claude/skills/run-experiment/SKILL.md) | checks everything is ready, runs the arms, watches them, handles routine errors, and writes a short honest summary | where the results go (if not known), and one go-ahead before it spends money |

## Try it

Open a clone of this repository in your assistant and say one of these:

- *"Show me how agenttrial works."* It runs the free demo of the [quick start](../start/quickstart.md), with no questions.
- *"Use the suite-design skill. I want to find out whether a coding guide helps a model keep a growing Python project working."*
- *"Use the blueprint-design skill. I want to test agents on a Go service, with a reviewer before the gate."*
- *"Use the run-experiment skill on EXPERIMENT.md."*

`suite-design` hands over to `run-experiment` when the suite is ready, and calls `blueprint-design` when you have no blueprint yet.

## What they never do

- Spend money without asking once first.
- Put a guide, model or budget inside a suite (it goes in an arm).
- Call an arm "better" from a single run, or leave out a stall or an error.

## Short guides for assistants

If your assistant does not load skills, point it to these short pages instead:

- [Using agenttrial](../agents/using-agenttrial.md): commands, exit codes, safety and cost rules.
- [Authoring suites](../agents/authoring-suites.md): the short loop for writing a suite.
- [Analyzing runs](../agents/analyzing-runs.md): how to read and describe results honestly.

## Next

- [Design a suite](design-a-suite.md) and [run an experiment](run-an-experiment.md) by hand, to see what the skills do.
