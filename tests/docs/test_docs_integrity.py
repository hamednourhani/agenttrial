"""Documentation integrity checks: links, anchors and the CLI commands shown in docs."""

from __future__ import annotations

import argparse
import re
import shlex
from pathlib import Path
from urllib.parse import unquote

from agenttrial.flowio.cli import build_parser

REPO_ROOT = Path(__file__).resolve().parents[2]
_FENCED_BASH_RE = re.compile(r"```(?:bash|sh)\n(.*?)\n```", re.DOTALL)
_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")


def _iter_doc_files() -> list[Path]:
    files: list[Path] = []
    for top in ("README.md", "AGENTS.md"):
        candidate = REPO_ROOT / top
        if candidate.is_file():
            files.append(candidate)
    files.extend(sorted((REPO_ROOT / "docs").rglob("*.md")))
    skills_dir = REPO_ROOT / ".claude" / "skills"
    if skills_dir.is_dir():
        files.extend(sorted(skills_dir.rglob("*.md")))
    return files


def _strip_fenced_blocks(text: str) -> list[str]:
    lines: list[str] = []
    in_fence = False
    fence_char = ""
    for line in text.splitlines():
        stripped = line.lstrip()
        if not in_fence and (stripped.startswith("```") or stripped.startswith("~~~")):
            in_fence = True
            fence_char = stripped[:3]
            continue
        if in_fence and stripped.startswith(fence_char):
            in_fence = False
            fence_char = ""
            continue
        if not in_fence:
            lines.append(line)
    return lines


def _github_slug(heading: str) -> str:
    cleaned = re.sub(r"`([^`]*)`", r"\1", heading)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = cleaned.strip().lower()
    cleaned = re.sub(r"[^\w\s-]", "", cleaned, flags=re.UNICODE)
    cleaned = re.sub(r"\s", "-", cleaned)
    return cleaned


def _heading_anchors(md_file: Path) -> set[str]:
    anchors: set[str] = set()
    counts: dict[str, int] = {}
    for line in _strip_fenced_blocks(md_file.read_text(encoding="utf-8")):
        match = _HEADING_RE.match(line)
        if match is None:
            continue
        base = _github_slug(match.group(2))
        seen = counts.get(base, 0)
        counts[base] = seen + 1
        anchors.add(base if seen == 0 else f"{base}-{seen}")
    return anchors


def _build_reference_cli_parser() -> argparse.ArgumentParser:
    parser = build_parser()
    parser.exit_on_error = False
    return parser


def _extract_agenttrial_commands(md_file: Path) -> list[list[str]]:
    text = md_file.read_text(encoding="utf-8")
    commands: list[list[str]] = []
    for block_match in _FENCED_BASH_RE.finditer(text):
        joined = re.sub(r"\\\n\s*", " ", block_match.group(1))
        for raw_line in joined.splitlines():
            line = re.sub(r"\s+#.*$", "", raw_line.strip())
            if not line or line.startswith("#"):
                continue
            for segment in re.split(r"\s*(?:&&|;)\s*", line):
                seg = segment.strip()
                if seg.startswith("uv run agenttrial "):
                    tokens = shlex.split(seg)[3:]
                    commands.append(tokens)
                elif seg.startswith("agenttrial "):
                    tokens = shlex.split(seg)[1:]
                    commands.append(tokens)
    return commands


def test_all_relative_links_and_anchors_resolve() -> None:
    doc_files = _iter_doc_files()
    anchor_cache: dict[Path, set[str]] = {}
    broken: list[str] = []

    for md_file in doc_files:
        rel_src = md_file.relative_to(REPO_ROOT)
        for line in _strip_fenced_blocks(md_file.read_text(encoding="utf-8")):
            for match in _MD_LINK_RE.finditer(line):
                target = match.group(1)
                if target.startswith(("http://", "https://", "mailto:", "file://")):
                    continue
                path_part, _, fragment = target.partition("#")
                dest = md_file if not path_part else (md_file.parent / unquote(path_part)).resolve()
                if not dest.exists():
                    broken.append(f"{rel_src}: missing target {target}")
                    continue
                if fragment and dest.is_file() and dest.suffix == ".md":
                    anchors = anchor_cache.setdefault(dest, _heading_anchors(dest))
                    if fragment not in anchors:
                        broken.append(f"{rel_src}: missing anchor {target}")

    assert not broken, f"Broken relative links/anchors: {broken}"


_REPO_BLOB = "https://github.com/hamednourhani/agenttrial/blob/main/"
_README_TARGET_RE = re.compile(r"\]\(([^)\s]+)\)")


def test_readme_links_are_absolute_and_point_at_files_that_exist() -> None:
    """PyPI shows the README as text and does not resolve relative links, so they would 404."""
    relative: list[str] = []
    missing: list[str] = []
    anchor_cache: dict[Path, set[str]] = {}
    # `\]\(` also finds the link around a badge image: `[![alt](image)](target)`
    for line in _strip_fenced_blocks((REPO_ROOT / "README.md").read_text(encoding="utf-8")):
        for match in _README_TARGET_RE.finditer(line):
            target = match.group(1)
            if target.startswith(_REPO_BLOB):
                path_part, _, fragment = target[len(_REPO_BLOB) :].partition("#")
                dest = REPO_ROOT / unquote(path_part)
                if not dest.exists():
                    missing.append(target)
                elif fragment and dest.suffix == ".md":
                    anchors = anchor_cache.setdefault(dest, _heading_anchors(dest))
                    if fragment not in anchors:
                        missing.append(target)
            elif not target.startswith(("http://", "https://", "mailto:", "#")):
                relative.append(target)
    assert not relative, f"README links that break on PyPI (make them absolute): {relative}"
    assert not missing, f"README links to files or anchors that do not exist: {missing}"


def test_documented_agenttrial_bash_commands_parse() -> None:
    parser = _build_reference_cli_parser()
    doc_files = [REPO_ROOT / "README.md", *sorted((REPO_ROOT / "docs").rglob("*.md"))]
    checked = 0
    failures: list[str] = []

    for md_file in doc_files:
        rel = md_file.relative_to(REPO_ROOT)
        for tokens in _extract_agenttrial_commands(md_file):
            if not tokens or tokens[0].startswith("<") or tokens[0] == "--help":
                continue
            checked += 1
            try:
                parser.parse_args(tokens)
            except (argparse.ArgumentError, SystemExit) as exc:
                failures.append(f"{rel}: agenttrial {' '.join(tokens)} -> {exc}")

    assert checked > 0, "Expected at least one documented agenttrial bash command"
    assert not failures, f"Documented CLI commands failed argparse check: {failures}"
