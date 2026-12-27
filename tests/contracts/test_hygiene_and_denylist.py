"""Repository hygiene checks: ASCII dashes, src/ denylist, local paths, secrets, private info.

Private terms (personal email, employer, private project names) must never be listed in this
public file. Put them one per line in a gitignored ``.private-denylist`` at the repo root, or point
``AGENTTRIAL_PRIVATE_DENYLIST`` at such a file. CI has no denylist, so that part runs locally.
A line containing ``hygiene-allow`` is exempt from the email and URL-credential checks.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

_SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "dist",
    "build",
    "agenttrial_runs",
    ".workspaces",
}
_TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".json",
    ".toml",
    ".txt",
    ".sh",
    ".yml",
    ".yaml",
}
_LONG_DASHES = ("\u2014", "\u2013")

# Constructed so this test file does not match its own denylist/secret patterns.
_FORBIDDEN_IN_SRC = (
    "agent" + "-decay",
    "b2b" + "_retail",
    "exp" + "01",
    "lang" + "chain",
    "lang" + "graph",
)
_LOCAL_PATH_RE = re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+")
_SECRET_RES = (
    re.compile(r"\b" + "sk" + r"-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\b" + "ghp" + r"_[A-Za-z0-9]{20,}"),
    re.compile(r"\b" + "gho" + r"_[A-Za-z0-9]{20,}"),
    re.compile(r"\b" + "AI" + r"za[0-9A-Za-z_-]{20,}"),
    re.compile("PRIVATE" + " KEY"),
    re.compile(r"\b" + "AK" + r"IA[0-9A-Z]{16}\b"),
    re.compile(r"\b" + "xo" + r"x[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\b" + "github" + r"_pat_[A-Za-z0-9_]{20,}"),
    re.compile("Bear" + r"er\s+[A-Za-z0-9._~+/-]{20,}=*"),
)
_ALLOW_MARKER = "hygiene" + "-allow"
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
_ALLOWED_EMAIL_RE = re.compile(
    r"@(?:example\.(?:com|org|net)|[A-Za-z0-9.-]*noreply[A-Za-z0-9.-]*)$", re.IGNORECASE
)
_URL_CREDENTIALS_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@")
_MACHINE_LINK_RES = (
    re.compile("fi" + r"le://(?:/[A-Za-z0-9~_.-]|[A-Za-z]:|[A-Za-z0-9.-]+/)"),
    re.compile(r"\b[A-Za-z]:\\(?:Users|Documents and Settings)\\[A-Za-z0-9._-]+"),
)
_PRIVATE_DENYLIST_ENV = "AGENTTRIAL_PRIVATE_DENYLIST"
_PRIVATE_DENYLIST_FILE = REPO_ROOT / ".private-denylist"


def load_private_terms(path: Path | None = None) -> tuple[str, ...]:
    """Return lowercased private terms from the local denylist file (empty when absent)."""
    if path is None:
        env = os.environ.get(_PRIVATE_DENYLIST_ENV)
        path = Path(env) if env else _PRIVATE_DENYLIST_FILE
    if not path.is_file():
        return ()
    terms: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        term = raw.strip()
        if term and not term.startswith("#"):
            terms.append(term.lower())
    return tuple(terms)


def scan_line_for_private_info(line: str, private_terms: tuple[str, ...]) -> list[str]:
    """Return labels of personal-info, machine-link, or private-term findings in one line."""
    findings: list[str] = []
    allowed = _ALLOW_MARKER in line
    if not allowed:
        if _URL_CREDENTIALS_RE.search(line):
            findings.append("credentials in URL")
        without_urls = _URL_CREDENTIALS_RE.sub("", line)
        findings.extend(
            f"email {m.group(0)}"
            for m in _EMAIL_RE.finditer(without_urls)
            if not _ALLOWED_EMAIL_RE.search(m.group(0))
        )
    findings.extend("local machine link" for pattern in _MACHINE_LINK_RES if pattern.search(line))
    lower = line.lower()
    findings.extend(
        f"private term #{i + 1}" for i, term in enumerate(private_terms) if term in lower
    )
    return findings


def _iter_repo_text_files() -> list[Path]:
    files: list[Path] = []
    for path in sorted(REPO_ROOT.rglob("*")):
        if not path.is_file():
            continue
        if any(part in _SKIP_DIRS for part in path.relative_to(REPO_ROOT).parts):
            continue
        if path.suffix in _TEXT_SUFFIXES or path.name in {"CODEOWNERS", "LICENSE"}:
            files.append(path)
    return files


def test_no_long_dashes_anywhere() -> None:
    offenders: list[str] = []
    for path in _iter_repo_text_files():
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if any(dash in line for dash in _LONG_DASHES):
                offenders.append(f"{path.relative_to(REPO_ROOT)}:{lineno}")
    assert not offenders, f"Long dashes found (use ASCII '-'): {offenders}"


def test_src_has_no_forbidden_terms() -> None:
    offenders: list[str] = []
    for path in sorted(SRC_DIR.rglob("*.py")):
        lower = path.read_text(encoding="utf-8").lower()
        for term in _FORBIDDEN_IN_SRC:
            if term in lower:
                offenders.append(f"{path.relative_to(REPO_ROOT)}: {term}")
    assert not offenders, f"Forbidden vendor/legacy/domain terms in src/: {offenders}"


def test_no_real_local_paths_or_secrets() -> None:
    path_hits: list[str] = []
    secret_hits: list[str] = []
    for path in _iter_repo_text_files():
        rel = path.relative_to(REPO_ROOT)
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for match in _LOCAL_PATH_RE.finditer(line):
                token = match.group(0)
                if "<" in token or ">" in token:
                    continue
                path_hits.append(f"{rel}:{lineno}: {token}")
            for pattern in _SECRET_RES:
                if pattern.search(line):
                    secret_hits.append(f"{rel}:{lineno}: {pattern.pattern}")
    assert not path_hits, f"Real local paths found: {path_hits}"
    assert not secret_hits, f"Secret-like patterns found: {secret_hits}"


def test_no_personal_info_machine_links_or_private_terms() -> None:
    private_terms = load_private_terms()
    hits: list[str] = []
    for path in _iter_repo_text_files():
        rel = path.relative_to(REPO_ROOT)
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            hits.extend(
                f"{rel}:{lineno}: {label}"
                for label in scan_line_for_private_info(line, private_terms)
            )
    assert not hits, f"Personal info, local machine links, or private terms found: {hits}"


def test_private_info_scanner_detects_and_allows(tmp_path: Path) -> None:
    # Strings are assembled so this file never contains a real-looking finding.
    at = "@"
    assert scan_line_for_private_info("mail me: jane.doe" + at + "corp-mail.io", ()) == [
        "email jane.doe" + at + "corp-mail.io"
    ]
    allowed_emails = "ci" + at + "example.com and bot" + at + "users.noreply.github.com"
    assert scan_line_for_private_info(allowed_emails, ()) == []
    assert scan_line_for_private_info("https://user:pw" + at + "host.test/x", ()) == [
        "credentials in URL"
    ]
    allow_line = "https://user:pw" + at + "host.test/x  # " + "hygiene" + "-allow"
    assert scan_line_for_private_info(allow_line, ()) == []
    assert scan_line_for_private_info("see fi" + "le:///opt/notes.md", ()) == ["local machine link"]
    assert scan_line_for_private_info("rejects `fi" + "le:///` links", ()) == []
    deny = tmp_path / "denylist"
    deny.write_text("# comment\nAcme Secret Project\n\n", encoding="utf-8")
    terms = load_private_terms(deny)
    assert terms == ("acme secret project",)
    assert scan_line_for_private_info("built for ACME secret project", terms) == ["private term #1"]
    assert load_private_terms(tmp_path / "missing") == ()
