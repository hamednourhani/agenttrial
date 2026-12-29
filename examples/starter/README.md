# starter (example suite)

Two tiny tasks on the `starter` blueprint, so you can try the whole tool for free: no model, no Docker, no key.

```
agenttrial validate examples/starter --blueprint blueprints/starter
agenttrial build --suite examples/starter --blueprint blueprints/starter \
    --runs-root <runs folder> --experiment try-01 --arm stub
agenttrial run --runs-root <runs folder> --experiment try-01 --arm stub --yes
```

Arms (in `treatments/`): `stub` answers right (task_01 needs a second round), `wrong` never gets task_01 right, so the loop stalls (exit 6) and can be resumed.
