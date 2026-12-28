# ADR-0020: YAML Schemas, Multi-File Suites and the Parser Dependency

- **Status:** Proposed
- **Date:** 2026-12-28
- **Enforced by:** planned: schema tests for every kind, a loader test with the YAML pitfalls (`on`, `off`, `yes`, `no`, duplicate keys, anchors, custom tags), `tests/allowed_deps.txt` for the new runtime dependency, a compile-and-hash determinism test.
- **Design record:** [RFC-0004](../../design/0004-flow-runner-and-stage-model.md), section 3.4; drafts in [flow-v1](../../design/flow-v1/README.md).

## Context
Commands such as `go build` or `docker run` are awkward in JSON, one large file cannot be split by concern, and a small change touches a big diff. Schemas are also JSON today.

## Decision
1. **Authoring is YAML, multi-file.** A suite is a folder: `suite.yaml`, `flows/`, `stages/`, `environments/`, `tasks/` and hidden files. The loader follows names and **compiles** everything into one frozen form in `snapshot/`. What is hashed is the compiled form, not the source files. Small suites may inline flows and stages in `suite.yaml`.
2. **Every kind uses the same envelope** (`kind`, `version`, `name`, `spec`). Schemas are written in YAML (JSON Schema vocabulary) and live in a new, versioned schema folder; no new JSON schemas.
3. **A safe YAML parser becomes a runtime dependency** (change to `tests/allowed_deps.txt`, INV-12). The loader must follow YAML 1.2 or be strict enough to reject YAML 1.1 surprises: a bare `on`, `off`, `yes` or `no` read as a boolean (this already bit a draft key), duplicate keys, custom tags, and includes outside the suite folder. The library is chosen in the implementation PR.
4. **Path containment** stays: every path resolves inside the suite folder; symlinks and `../` fail before snapshotting.
5. **Versions continue** for existing kinds (`Suite` v2, `Treatment` v6); new kinds start at v1.

## Consequences & Trade-Offs
- **Pros:** commands and multi-line scripts read well; small focused files; smaller diffs; one consistent convention.
- **Cons:** a new dependency and its supply-chain risk; YAML has pitfalls the loader must police; a breaking change for authors of `suite.json`.

## Revisit When
A better-specified format than YAML is wanted; or the dependency becomes a problem.
