"""Governance meta-checks: every invariant and every new ADR names a check that exists."""

from __future__ import annotations

import json
import re

from arch_helpers import BASELINE_PATH, REPO_ROOT, backticked, unresolved_checks

_INV_LINE_RE = re.compile(r"^- \*\*(INV-\d+)\b", re.MULTILINE)
_INV_REF_RE = re.compile(r"\bINV-\d+\b")
_ADR_FILE_RE = re.compile(r"^(\d{4})-.+\.md$")
_ENFORCED_MARK = "*Enforced by:*"
_INSTEAD_MARK = "*Instead:*"
_FIRST_ADR_WITH_ENFORCED_BY = 10


def _invariants() -> dict[str, str]:
    """Map each invariant id to its "Enforced by" text."""
    found: dict[str, str] = {}
    for line in (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8").splitlines():
        match = _INV_LINE_RE.match(line)
        if not match:
            continue
        inv = match.group(1)
        assert inv not in found, f"{inv} is defined twice in AGENTS.md"
        assert _ENFORCED_MARK in line, f"{inv} has no {_ENFORCED_MARK} part"
        found[inv] = line.split(_ENFORCED_MARK, 1)[1].split(_INSTEAD_MARK, 1)[0]
    return found


def test_invariants_name_checks_that_exist() -> None:
    invariants = _invariants()
    assert invariants, "AGENTS.md lists no invariants"
    bad = {
        inv: unresolved_checks(backticked(text))
        for inv, text in invariants.items()
        if unresolved_checks(backticked(text))
    }
    assert not bad, (
        f"Invariants name checks that do not exist (renamed or deleted test?): {bad}. "
        "Fix the name in AGENTS.md or restore the check."
    )


def test_gatekeeper_only_invariants_do_not_grow() -> None:
    baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    allowed = set(baseline["gatekeeper_only_invariants"])
    only_review = {inv for inv, text in _invariants().items() if not backticked(text)}
    new = sorted(only_review - allowed)
    assert not new, (
        f"Invariants with no automated check: {new}. Give each a named check, or (for a "
        "deliberate exception) add it to gatekeeper_only_invariants in "
        "tests/architecture/baseline.json with an ADR reference."
    )


def test_invariant_references_point_to_existing_invariants() -> None:
    known = set(_invariants())
    stale: list[str] = []
    candidates = [
        REPO_ROOT / "README.md",
        *sorted((REPO_ROOT / "docs").rglob("*.md")),
        *sorted((REPO_ROOT / ".claude").rglob("*.md")),
        *sorted((REPO_ROOT / "src" / "agenttrial").rglob("AGENTS.md")),
        REPO_ROOT / "tests" / "AGENTS.md",
    ]
    for path in candidates:
        for ref in sorted(set(_INV_REF_RE.findall(path.read_text(encoding="utf-8")))):
            if ref not in known:
                stale.append(f"{path.relative_to(REPO_ROOT)}: {ref}")
    assert not stale, f"References to invariants that AGENTS.md does not define: {stale}"


def test_adrs_from_0010_state_what_enforces_them() -> None:
    problems: list[str] = []
    for path in sorted((REPO_ROOT / "docs" / "adr").iterdir()):
        match = _ADR_FILE_RE.match(path.name)
        if not match or int(match.group(1)) < _FIRST_ADR_WITH_ENFORCED_BY:
            continue
        header = [
            line
            for line in path.read_text(encoding="utf-8").splitlines()[:12]
            if line.startswith("- **Enforced by:**")
        ]
        if not header:
            problems.append(f"{path.name}: no '- **Enforced by:**' header line")
            continue
        text = header[0]
        if "review-only" in text.lower():
            continue
        tokens = backticked(text)
        if not tokens:
            problems.append(f"{path.name}: names no check and is not marked review-only")
        missing = unresolved_checks(tokens, strict=False)
        problems.extend(f"{path.name}: unknown check `{t}`" for t in missing)
    assert not problems, "\n".join(problems)
