"""The quick start shows the starter files so a first run needs no clone: they must be exact."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = (ROOT / "docs/guides/quickstart.md").read_text(encoding="utf-8")


def test_the_quickstart_shows_every_starter_file_exactly() -> None:
    files = [
        p for base in ("blueprints/starter", "examples/starter") for p in (ROOT / base).rglob("*")
    ]
    shown = [
        p for p in files if p.is_file() and p.name != "README.md" and "__pycache__" not in p.parts
    ]
    assert len(shown) == 16
    for path in shown:
        assert path.read_text(encoding="utf-8").rstrip() in PAGE, (
            f"{path.relative_to(ROOT)} differs"
        )
