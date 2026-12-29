# minimal-go: the smallest Go suite that runs

Two tiny tasks for an agent that writes a Go program, using the [`longitudinal-go`](../../blueprints/longitudinal-go/README.md) blueprint. It ships a `stub` arm, so you can try the whole tool for free.

```bash
docker/build.sh longitudinal-python && docker/build.sh longitudinal-go   # once
uv run agenttrial validate examples/minimal-go
export AGENT_API_KEY=unused      # the stage lists a key; the stub ignores it
uv run agenttrial run --runs-root ~/runs --experiment try-go --suite examples/minimal-go \
  --arm stub --yes
```

It ends with `done: 2 task(s) finished`. The tasks, the hidden scenarios and the protocol are the same for every language.
