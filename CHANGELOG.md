# Changelog

All notable changes to `agenttrial` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.0] - 2026-12-25

### Changed
- Raised operational safety defaults so multi-file runs do not stall prematurely (tighten on demand via CLI flags):
  - `--max-iters`: `5` -> `10`
  - `--max-task-tokens`: `8,000,000` -> `20,000,000`
  - `--max-response-tokens`: `8,192` -> `16,384`
  - `--step-cap`: `60` -> `150`
  - `--request-timeout`: `120.0s` -> `240.0s`
  - `--provider-retries`: `3` -> `5`
- Documented the generous-defaults / tighten-on-demand policy in `docs/reference/cli.md`.

### Added
- `pip-audit` dependency vulnerability audit in PR CI (`.github/workflows/ci.yml`).
- Auto-creation of GitHub Releases on `v*` tags after PyPI publish.
- `CONTRIBUTING.md` and `.github/CODEOWNERS`.
- README badges, PyPI install instructions (`pip`, `pipx`, `uv`), example `REPORT.md` table, and layer-boundary Mermaid diagram in `docs/architecture.md`.

## [0.1.0] - 2026-12-25

### Added
- Longitudinal A/B experiment engine with snapshot-first isolation, append-only `run-log.jsonl`, deterministic `REPORT.md`, resume, and `--fork-from` arm branching.
- Phase 1 adapters: `local_git` workspace, `direct_api` and scripted `stub` agents, `python_callable` smoke check, `python_subprocess` black-box gate, and `baseline_git` / `python_ast` metrics collectors.
- Five versioned JSON Schemas (`suite`, `scenario`, `provenance`, `treatment`, `run-log`) with in-memory upcaster and strict path-privacy scrubbing.
- Full CLI (`validate`, `inspect`, `adapters`, `schemas`, `guide`, `run`, `status`, `report`) with `--json` output and exit codes `0`-`7`.
- Bundled vendor-agnostic skills (`suite-design` and `run-experiment`) for AI assistants.
- Recorded `extensions.direct_api.truncated_responses` for `finish_reason=length` turns.
- Resumable operational flags: `--max-response-tokens`, `--request-timeout`, and `--provider-retries`, with unified `limits_changed` logging across tasks.
- Initial PyPI Trusted Publishing release (`agenttrial==0.1.0`).
