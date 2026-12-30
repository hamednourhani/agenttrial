#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

echo "==> ruff check"
uv run ruff check .

echo "==> pyright"
uv run pyright

echo "==> import-linter"
uv run lint-imports

echo "==> validate the example suite"
uv run agenttrial validate examples/starter --blueprint blueprints/starter

echo "==> pytest"
uv run pytest

echo "All checks passed."
