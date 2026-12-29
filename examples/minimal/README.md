# minimal: the smallest suite that runs

Two tiny Python tasks, in the flow format, using the `longitudinal-python` blueprint. It exists so you can try the whole tool for free.

```bash
uv run agenttrial validate examples/minimal
export AGENT_API_KEY=unused     # the stage lists a key; the stub ignores it
uv run agenttrial run --runs-root ~/runs --experiment try-01 --suite examples/minimal \
  --arm stub --yes
```

The suite ships one arm, `treatments/stub/`: its script (`stub/script.json`) replays a fixed answer per task instead of calling a model, so the run costs nothing. See [the quick start](../../docs/guides/quickstart.md).
