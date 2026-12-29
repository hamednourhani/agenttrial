# minimal-typescript: the smallest TypeScript suite that runs

Two tiny tasks for an agent that writes a TypeScript program, using the [`longitudinal-typescript`](../../blueprints/longitudinal-typescript/README.md) blueprint. It ships a `stub` arm, so you can try the whole tool for free.

```bash
docker/build.sh longitudinal-python && docker/build.sh longitudinal-typescript   # once
uv run agenttrial validate examples/minimal-typescript
export AGENT_API_KEY=unused      # the stage lists a key; the stub ignores it
uv run agenttrial run --runs-root ~/runs --experiment try-typescript --suite examples/minimal-typescript \
  --arm stub --yes
```

It ends with `done: 2 task(s) finished`. The tasks, the hidden scenarios and the protocol are the same for every language.
