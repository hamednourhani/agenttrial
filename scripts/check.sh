#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

echo "==> ruff check"
uv run ruff check .

echo "==> pyright"
uv run pyright

echo "==> import-linter"
uv run lint-imports

echo "==> pytest"
uv run pytest

echo "All checks passed."
