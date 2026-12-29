# ADR-0017: Environments, Containers and Mandatory Requirements

- **Status:** Proposed
- **Date:** 2026-12-28
- **Enforced by:** planned: environment contract tests, a real container run in CI with no skip, preflight tests (all problems at once, nothing spent), an infrastructure-error test.
- **Design record:** [RFC-0004](../../design/0004-flow-runner-and-stage-model.md), sections 5 and 6.

## Context
Agent-written code runs on the host today, and a missing toolchain fails after a model call has been paid for. We want any language, optional isolation, and checks before any spend. The `command` adapters ([ADR-0012](../../adr/0012-language-neutral-command-adapters.md)) already prove the language-neutral idea.

## Decision
1. **`Environment` is a kind and a contract:** where a stage runs. It declares `requirements()` (mandatory, may return an empty list), `capabilities()` (what scope it can enforce) and `run(request)`. `host` is the default when a stage names no environment. `container` and `stub` are the first components; new places (a remote runner) are new environment types, never new stage kinds. The type name is open and resolved by the registry.
2. **Container environment:** one container per stage and an image pinned by digest; a tag without a digest is resolved once at the start and frozen. Images come from a public pinned image, a local image, or a Dockerfile in the suite (build context is that stage's folder only, never the workspace). No registry login in v1. Mounts use logical names only; a stage sees only the workspace paths the flow lists (read only or writable) plus its result folder; no docker socket, no privileged mode, no published host ports.
3. **Network is a plain value passed to the engine** (default `none`), plus `env` and `engine_args` as escape hatches. We build no network modes and no `services` in v1; the author's own script does any wiring. A build that must download packages uses a prepare stage with the network allowed.
4. **Mandatory preflight.** `validate` and `run` ask every component for its requirements (a binary and version, a running daemon, an image, an environment variable name) and print **all** problems at once, with how to fix each, before any model call and before any spend.
5. **A daemon that dies mid-run is an infrastructure error** (resumable, exit `7`), never a task failure.
6. **CI installs the container engine and runs the container tests for real. No skip.** `scripts/check.sh` needs it too. Users who never use containers need nothing.

## Consequences & Trade-Offs
- **Pros:** any language is an image plus commands; real isolation where wanted; failures show up before money is spent; the container is the mechanism that makes [ADR-0015](0015-access-enforcement.md) real.
- **Cons:** making `requirements()` mandatory is a breaking change for every adapter (ours are updated in the same change); the CI and contributors need a container engine; a container reduces what agent-written code can do to the host but is not claimed to be a hard sandbox.

## Revisit When
Services, several images per stage, registry login or a remote environment are needed (each an additive change to the environment `spec`).
