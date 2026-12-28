# Standing Brief

Implement a Java command-line program that works as a tiny in-memory system. The program is started once per test scenario, so each process starts with empty state; it must not read or write files.

## Protocol

- Read **one JSON request per line** from standard input and write **exactly one JSON response per line** to standard output, flushing after every line. Write nothing else to standard output (use standard error for debugging).
- Requests are flat JSON objects whose values are strings or integers, for example `{"op": "ping"}` or `{"op": "adjust_qty", "id": "SKU-1", "delta": 5}`.
- Every response is a JSON object:
  - On success: `{"ok": true, "data": {...}}`
  - On failure: `{"ok": false, "error": {"code": "<UPPER_SNAKE_CODE>", "message": "<text>"}}`
- `ok` must be a JSON boolean. Counts and quantities must be written as JSON integers (`5`, never `5.0`).
- Keep going after a failed request; stop only when standard input ends.

## Project layout

- Java 21, standard library only (no Maven or Gradle dependencies; the JDK has no JSON library, so parse and write these simple JSON objects by hand).
- Source files live under `src/` (default package). The entry point is a class named `Main` with `public static void main(String[] args)` in `src/Main.java`. The build command is `javac` over every `.java` file under `src/`, and the program is started as `java Main`.
