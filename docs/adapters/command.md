# `command` Smoke Check and Gate

Language-neutral adapters ([ADR-0012](../adr/0012-language-neutral-command-adapters.md)). They let a suite for any language with a command-line toolchain (Go, Java, Rust, ...) use the same scenario files, cumulative gating, and feedback as the Python adapters. Nothing in `core/` knows the language.

## Smoke check: `"type": "command"`

Runs after each agent turn. Passes when the build command exits `0`.

```json
{ "type": "command", "command": ["go", "build", "-o", "{out}/app", "."], "timeout_seconds": 120 }
```

- `command`: argument list (no shell; write `["sh", "-c", "..."]` if you need one). `{out}` in any argument is a fresh temporary directory **outside** the workspace, so build outputs never enter the agent's workspace, diff stats or export.
- `timeout_seconds` (default `120`), `env_passthrough` (extra environment variable names).
- Build failure reports kind `boot_syntax` with the last 512 bytes of output (workspace paths replaced by `.`), timeout reports `timeout`, a missing tool reports `boot_runtime`.

## Gate: `"type": "command"`

```json
{
  "type": "command",
  "build_command": ["go", "build", "-o", "{out}/app", "."],
  "command": ["{out}/app"],
  "scenarios_dir": "scenarios",
  "timeout_seconds": 120,
  "step_timeout_seconds": 10
}
```

For every active scenario (cumulative through the current task, minus superseded ones) the gate starts a **fresh process** running `command` in the workspace. It writes one JSON request per line to stdin and reads one JSON response line from stdout. The response envelope and comparison rules are the same as `python_subprocess`:

- success `{"ok": true, "data": {...}}`; failure `{"ok": false, "error": {"code": "UPPER_SNAKE", "message": "..."}}`; `ok` must be a strict boolean;
- `expect_ok`, `expect_data` (strict: same keys and JSON types, so `1` is not `1.0`), `expect_error_code`, `expect_strict_int_fields`, `repeat` with `{i}`, `supersedes`, `max_duration_ms`;
- `run_hook` and `invariant_hook` are Python-only and ignored by this gate.

Failure kinds: `boot_syntax` (build failed), `boot_runtime` (could not start, or exited before replying), `bad_response` (reply is not a JSON object with a strict `ok`), `step_mismatch`, `timeout` (no reply within `step_timeout_seconds`, or the gate budget is used up), `perf_budget`.

## Environment and safety

The program and the build run with an allow-listed environment only: `PATH`, `HOME`, `LANG`, `TMPDIR`, `JAVA_HOME`, `GOPATH`, `GOCACHE`, `GOFLAGS`, `GOTOOLCHAIN`, `GRADLE_USER_HOME`, plus names listed in `env_passthrough`. Provider API keys are never passed. Scenario files stay in the frozen snapshot and are never written into the workspace (INV-07).

## Examples

`examples/minimal-go`, `examples/minimal-java` and `examples/minimal-typescript` use the same two tasks and scenario files as `examples/minimal-v1`; the agent writes a Go, Java or TypeScript program that reads JSON lines on stdin and writes JSON lines on stdout. All stay offline-runnable with the `stub` agent.

## Toolchains

The suites need `go` (1.22 or newer), a JDK 21 (`javac`, `java`), or Node.js 24 or newer (TypeScript runs directly, types are stripped) on `PATH`. Set `GOTOOLCHAIN=local` on machines without network access to avoid toolchain downloads. The CI workflows install all of them.
