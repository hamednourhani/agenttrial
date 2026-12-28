# Sample Context Template

This file is an example `--context` input for `agenttrial run`.

- Keep the request handler small and explicit.
- Validate preconditions before mutating in-memory state.
- Use integers for counts and quantities (never floats).
- Keep all state inside the running process; no globals shared across requests beyond the item store.
