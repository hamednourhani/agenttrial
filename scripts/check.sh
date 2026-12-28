#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

echo "==> ruff check"
uv run ruff check .

echo "==> pyright"
uv run pyright

echo "==> import-linter"
uv run lint-imports

echo "==> validate minimal-v1"
uv run agenttrial validate examples/minimal-v1
uv run agenttrial validate examples/minimal-go
uv run agenttrial validate examples/minimal-java
uv run agenttrial validate examples/minimal-typescript

echo "==> pytest"
uv run pytest

echo "All checks passed."
