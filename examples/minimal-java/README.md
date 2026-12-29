# minimal-java: the smallest Java suite that runs

Two tiny tasks for an agent that writes a Java program, using the [`longitudinal-java`](../../blueprints/longitudinal-java/README.md) blueprint. It ships a `stub` arm, so you can try the whole tool for free.

```bash
docker/build.sh longitudinal-python && docker/build.sh longitudinal-java   # once
uv run agenttrial validate examples/minimal-java
export AGENT_API_KEY=unused      # the stage lists a key; the stub ignores it
uv run agenttrial run --runs-root ~/runs --experiment try-java --suite examples/minimal-java \
  --arm stub --yes
```

It ends with `done: 2 task(s) finished`. The tasks, the hidden scenarios and the protocol are the same for every language.
