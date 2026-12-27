# Compatibility corpus

Real experiment data written by every released runner (`v0.1.0` to `v0.6.0`), frozen as test
fixtures. Published results must stay readable: `status`, `report` and `--fork-from` must work on
all of them with today's code (RFC-0001 section 5.3, INV-05).

Two sets, each with one directory per release tag:

- `corpus/<tag>/`: an offline run of the bundled `examples/minimal-v1` suite with the `stub`
  agent, plus a forked arm written by the same release. It pins the log, treatment and snapshot
  structure, the historical `forked_from` shapes, and forking from old data. `workspace.bundle`
  is the baseline workspace as a git bundle, restored into `.workspaces/baseline/run-01` as the
  fork docs describe.
- `provider_corpus/<tag>/`: the same suite run by that release's own `direct_api` against a
  loopback fake provider (127.0.0.1, no network, no cost). It pins what stub runs cannot: served
  model, token counts, cost, a recorded provider retry, and the adapter extras that grew over
  releases. The fake answers one transient 503, then reads a missing file and writes the solution.

`MANIFEST.json` pins the SHA-256 of every fixture file, so a fixture cannot change by accident.
Both sets contain no real provider output: the "provider" is a local script.

**Never edit a fixture.** If a test fails, fix the code: the old data is the contract. When a
release is cut, add its tag to both sets and refresh the manifest:

1. `git worktree add <dir> <tag>`, `uv sync` there, then run
   `agenttrial run --suite examples/minimal-v1 --arm baseline --agent stub --stub-script examples/minimal-v1/stub_script.json --experiment-id corpus`
   and the same with `--arm forked --fork-from baseline@task_01`. For the provider set, serve a
   loopback endpoint (see `tests/wiring/fake_endpoint.py`) and run with `--agent direct_api
   --base-url <url> --api-key-env <VAR> --model fake-model --price-input-uncached 1.0
   --price-input-cached 0.5 --price-output 2.0 --experiment-id provider`.
2. Copy `run-log.jsonl`, `snapshot/` and `treatments/` into the tag's directory (for the stub set
   also create the bundle with `git -C .workspaces/baseline/run-01 bundle create
   <path>/workspace.bundle --all`). Use only fake values: no real keys, paths or hosts.
3. Regenerate `MANIFEST.json` (a JSON map of path relative to `tests/compat` to SHA-256).
