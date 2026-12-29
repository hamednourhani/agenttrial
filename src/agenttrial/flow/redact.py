"""The final, mandatory step: hide secrets in everything the run recorded (best effort).

It needs no variable name. It looks for the shape of secrets and for the long values of the
runner's own shell (see `scrub.py`), rewrites the text files of the run folder, and only
scans the workspace folders the stages wrote (their content belongs to the experiment).
"""

from __future__ import annotations

from pathlib import Path

from agenttrial.flow.scrub import Finding, Scrubber

_MAX_SCAN_BYTES = 1_000_000


def read_text(path: Path) -> tuple[str | None, str | None]:
    """(text, None) when the file can be scanned; (None, reason) when it cannot."""
    if path.is_symlink():
        return None, "symlink"
    try:
        if path.stat().st_size > _MAX_SCAN_BYTES:
            return None, "too_large"
        return path.read_text(encoding="utf-8"), None
    except UnicodeDecodeError:
        return None, "not_text"
    except OSError:
        return None, "unreadable"


_SKIP_DIRS = ("git",)
# the runner's own control files decide resume and freeze; they are never rewritten
_SKIP_FILES = ("findings.jsonl", "confirmed", "frozen.json", "state.yaml", "plan.txt")


def redact_run(
    run_dir: Path, workspace: Path, tracked: list[str], scrubber: Scrubber
) -> tuple[int, list[Finding]]:
    """(files rewritten, findings). A file that cannot be read as text is a finding too."""
    found: list[Finding] = []
    changed = 0
    for path in sorted(run_dir.rglob("*")):
        rel = path.relative_to(run_dir)
        if rel.parts[0] in _SKIP_DIRS or path.name in _SKIP_FILES:
            continue
        if not (path.is_file() or path.is_symlink()):
            continue
        text, why = read_text(path)
        if text is None:
            found.append(Finding("not_scanned", why or "unknown", f"run/{rel}", 1))
            continue
        clean, more = scrubber.text(text, f"run/{rel}")
        if clean != text:
            path.write_text(clean, encoding="utf-8")
            changed += 1
        found += more
    for folder in tracked:
        root = workspace / folder
        files = [root] if root.is_file() else sorted(root.rglob("*"))
        for f in files:
            if not (f.is_file() or f.is_symlink()):
                continue
            text, why = read_text(f)
            name = str(f.relative_to(workspace))
            if text is None:
                found.append(Finding("not_scanned", why or "unknown", name, 1))
            else:
                found += scrubber.scan(text, name)
    return changed, found
