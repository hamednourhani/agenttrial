# Contributing to `agenttrial`

Thank you for helping improve `agenttrial`. Please read [AGENTS.md](AGENTS.md) as well - it defines the repo invariants enforced by CI.

## Local Setup

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/hamednourhani/agenttrial.git
cd agenttrial
uv sync
```

## Development Rules

- **Follow the architecture and ADRs:** Read [docs/architecture.md](docs/architecture.md) and [docs/adr/README.md](docs/adr/README.md) before changing boundaries or schemas. Keep `import-linter` and the layer tests green (`flow/` imports only the standard library; `flowio/` may import `flow/`; PyYAML only in `yamlio.py`).
- **Keep `src/agenttrial/flow/` stage-agnostic:** no stage, adapter, vendor, container-engine or language names belong in the core. A new language or stage is a blueprint, not a core change.
- **Cover changes with tests:** Add or update unit, contract, or integration tests alongside code changes. Do not weaken the frozen schema hash guard (`tests/schemas/schema_hashes.json`).
- **Update docs and skills when behavior changes:** Keep `README.md`, `docs/`, and `.claude/skills/` aligned whenever CLI flags, outputs, schemas, or workflows change.
- **Hygiene:** Use ASCII `-` (no em/en dashes) in repo text files. Never commit API keys, secrets, or local filesystem paths. The hygiene test also rejects email addresses (except `example.*` and `noreply` domains), credentials in URLs, and `file:///` links. To block your own private terms (personal email, employer, private project names) without publishing them, list them one per line in a gitignored `.private-denylist` at the repo root, or set `AGENTTRIAL_PRIVATE_DENYLIST` to such a file. Mark an intentional fake with `hygiene-allow` on the same line.

## Pull Request Workflow

1. Create a focused branch off `main`.
2. Run the full verification gate locally before pushing:
   ```bash
   ./scripts/check.sh
   ```
   This runs `ruff`, `pyright`, `import-linter`, `agenttrial validate examples/starter --blueprint blueprints/starter`, and `pytest`. The container tests need a running Docker engine (they never skip; a missing engine is a failure).
3. Open a pull request against `main`. CI (`check`, `pip-audit`, and CodeQL) must pass before merge.
4. Keep PR descriptions concise with what changed and how you verified it.
