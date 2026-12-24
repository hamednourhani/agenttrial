# Sample Context Template

This file is an example `--context` input for `agenttrial run`.

- Keep each request handler small and explicit.
- Validate preconditions before mutating in-memory state.
- Use strict integers for counts and quantities (never booleans or floats).
- Keep system instances isolated; avoid module-level mutable state.
