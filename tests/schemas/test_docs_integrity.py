"""Documentation integrity checks: tagged JSON schemas, links/anchors, and CLI commands."""

from __future__ import annotations

import argparse
import json
import re
import shlex
from pathlib import Path
from urllib.parse import unquote

from agenttrial.core import SchemaRegistry

REPO_ROOT = Path(__file__).resolve().parents[2]
_TAGGED_JSON_RE = re.compile(r"```json schema=([a-z-]+)/v(\d+)\n(.*?)\n```", re.DOTALL)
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
    parser = argparse.ArgumentParser(prog="agenttrial", exit_on_error=False)
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", exit_on_error=False)
    p_val.add_argument("suite_path")
    p_val.add_argument("--json", action="store_true")

    p_ins = sub.add_parser("inspect", exit_on_error=False)
    p_ins.add_argument("suite_path")
    p_ins.add_argument("--json", action="store_true")

    p_adp = sub.add_parser("adapters", exit_on_error=False)
    p_adp.add_argument("--json", action="store_true")

    p_sch = sub.add_parser("schemas", exit_on_error=False)
    p_sch.add_argument("action", nargs="?", choices=["show"])
    p_sch.add_argument("kind", nargs="?")
    p_sch.add_argument("--json", action="store_true")

    p_gui = sub.add_parser("guide", exit_on_error=False)
    p_gui.add_argument("topic", choices=["using", "suites", "analysis"])

    p_sta = sub.add_parser("status", exit_on_error=False)
    p_sta.add_argument("experiment_id")
    p_sta.add_argument("--runs-root")
    p_sta.add_argument("--json", action="store_true")

    p_rep = sub.add_parser("report", exit_on_error=False)
    p_rep.add_argument("experiment_id")
    p_rep.add_argument("--runs-root")
    p_rep.add_argument("--json", action="store_true")

    p_run = sub.add_parser("run", exit_on_error=False)
    p_run.add_argument("--runs-root")
    p_run.add_argument("--suite")
    p_run.add_argument("--require-clean", action="store_true")
    p_run.add_argument("--experiment-id")
    p_run.add_argument("--arm")
    p_run.add_argument("--run-id")
    p_run.add_argument("--tasks")
    p_run.add_argument("--fork-from")
    p_run.add_argument("--agent", choices=["direct_api", "stub"])
    p_run.add_argument("--stub-script")
    p_run.add_argument("--base-url")
    p_run.add_argument("--api-key-env")
    p_run.add_argument("--model")
    p_run.add_argument("--temperature")
    p_run.add_argument("--max-response-tokens", type=int)
    p_run.add_argument("--context", action="append")
    p_run.add_argument("--metrics")
    p_run.add_argument("--price-input-uncached", type=float)
    p_run.add_argument("--price-input-cached", type=float)
    p_run.add_argument("--price-output", type=float)
    p_run.add_argument("-v", "--verbose", action="store_true")
    p_run.add_argument("-q", "--quiet", action="store_true")
    p_run.add_argument("--log-level")
    p_run.add_argument("--log-http", action="store_true")
    p_run.add_argument("--max-iters", type=int)
    p_run.add_argument("--max-task-tokens", type=int)
    p_run.add_argument("--auto-smoke-retries", type=int)
    p_run.add_argument("--step-cap", type=int)
    p_run.add_argument("--json", action="store_true")

    return parser


def _extract_agenttrial_commands(md_file: Path) -> list[list[str]]:
    text = md_file.read_text(encoding="utf-8")
    commands: list[list[str]] = []
    for block_match in _FENCED_BASH_RE.finditer(text):
        joined = re.sub(r"\\\n\s*", " ", block_match.group(1))
        for raw_line in joined.splitlines():
            line = raw_line.strip()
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


def test_all_tagged_json_blocks_in_docs_validate_via_registry() -> None:
    registry = SchemaRegistry()
    doc_files = [REPO_ROOT / "README.md", *sorted((REPO_ROOT / "docs").rglob("*.md"))]
    count = 0
    for md_file in doc_files:
        text = md_file.read_text(encoding="utf-8")
        for match in _TAGGED_JSON_RE.finditer(text):
            kind, version, body = match.group(1), match.group(2), match.group(3)
            payload = json.loads(body)
            assert payload.get("schema_version") == version, (
                f"{md_file.relative_to(REPO_ROOT)}: tagged version mismatch for {kind}/v{version}"
            )
            registry.load(kind, payload)
            count += 1
    assert count >= 8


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
