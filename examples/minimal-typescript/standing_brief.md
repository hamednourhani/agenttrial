# Standing Brief

Implement a TypeScript command-line program that works as a tiny in-memory system. The program is started once per test scenario, so each process starts with empty state; it must not read or write files.

## Protocol

- Read **one JSON request per line** from standard input and write **exactly one JSON response per line** to standard output, flushing after every line. Write nothing else to standard output (use standard error for debugging).
- Requests are flat JSON objects whose values are strings or integers, for example `{"op": "ping"}` or `{"op": "adjust_qty", "id": "SKU-1", "delta": 5}`.
- Every response is a JSON object:
  - On success: `{"ok": true, "data": {...}}`
  - On failure: `{"ok": false, "error": {"code": "<UPPER_SNAKE_CODE>", "message": "<text>"}}`
- `ok` must be a JSON boolean. Counts and quantities must be written as JSON integers (`5`, never `5.0`).
- Keep going after a failed request; stop only when standard input ends.

## Project layout

- TypeScript run directly by Node.js 24 or newer, standard library only (no npm packages, no network, no build step, no `package.json` needed).
- Node strips types, so use only erasable TypeScript: type annotations, `type`, `interface` and generics are fine; do NOT use `enum`, `namespace` or constructor parameter properties. Imports of your own files must include the `.ts` extension.
- The entry point is `src/main.ts`. The program is started as `node src/main.ts` from the project root, and reads lines from standard input (for example with `node:readline`).
