"""Thin CLI entry point for agenttrial.

Full command implementations ship in Phase 1 Step 7.
"""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    """Run the agenttrial CLI and return a process exit code."""
    _ = argv if argv is not None else sys.argv[1:]
    sys.stderr.write("agenttrial CLI commands are not implemented yet (scheduled for Step 7).\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
