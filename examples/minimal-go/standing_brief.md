# Standing Brief

Implement a Go command-line program that works as a tiny in-memory system. The program is started once per test scenario, so each process starts with empty state; it must not read or write files.

## Protocol

- Read **one JSON request per line** from standard input and write **exactly one JSON response per line** to standard output, flushing after every line. Write nothing else to standard output (use standard error for debugging).
- Requests are flat JSON objects whose values are strings or integers, for example `{"op": "ping"}` or `{"op": "adjust_qty", "id": "SKU-1", "delta": 5}`.
- Every response is a JSON object:
  - On success: `{"ok": true, "data": {...}}`
  - On failure: `{"ok": false, "error": {"code": "<UPPER_SNAKE_CODE>", "message": "<text>"}}`
- `ok` must be a JSON boolean. Counts and quantities must be written as JSON integers (`5`, never `5.0`).
- Keep going after a failed request; stop only when standard input ends.

## Project layout

- Go 1.22 or newer, standard library only (no network, no third-party modules).
- `go.mod` at the project root containing `module app` and `go 1.22`.
- The `main` package lives in the project root (`main.go`, plus more files in `package main` if you want). The build command is `go build .`.
