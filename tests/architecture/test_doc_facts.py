"""Doc-facts checks: facts stated in docs must match what is on disk."""

from __future__ import annotations

import re

from arch_helpers import REPO_ROOT, backticked

from agenttrial.flowio.cli import build_parser

_ADR_DIR = REPO_ROOT / "docs" / "adr"
_ADR_FILE_RE = re.compile(r"^(\d{4})-.+\.md$")


def _adr_files() -> list[str]:
    return sorted(p.name for p in _ADR_DIR.iterdir() if _ADR_FILE_RE.match(p.name))


def test_adr_numbers_are_contiguous_from_0001() -> None:
    numbers = [int(name[:4]) for name in _adr_files()]
    assert numbers == list(range(1, len(numbers) + 1)), f"ADR numbering has gaps: {numbers}"


def test_adr_index_lists_exactly_the_adr_files() -> None:
    index = (_ADR_DIR / "README.md").read_text(encoding="utf-8")
    linked = sorted(re.findall(r"\]\((\d{4}-[^)]+\.md)\)", index))
    assert linked == _adr_files(), "docs/adr/README.md index and the ADR files disagree"


def test_adr_ranges_in_llms_txt_and_architecture_match_the_files() -> None:
    last = _adr_files()[-1][:4]
    llms = (REPO_ROOT / "llms.txt").read_text(encoding="utf-8")
    assert f"ADR-0001 to ADR-{last}" in llms, f"llms.txt ADR range is not 0001..{last}"
    arch = (REPO_ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    assert f"(0001-{last})" in arch, f"architecture.md ADR range is not 0001..{last}"


def test_schema_kind_count_in_architecture_matches_schemas_folder() -> None:
    kinds = list((REPO_ROOT / "schemas").glob("*.schema.yaml"))
    arch = (REPO_ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    match = re.search(r"schemas/\s+# (\d+) YAML schemas", arch)
    assert match, "architecture.md no longer states the schema count"
    assert int(match.group(1)) == len(kinds)


def _agents_list(label: str) -> set[str]:
    text = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    segment = text.split(f"Current {label}:", 1)[1].split(".", 1)[0]
    return set(backticked(segment))


def test_agents_md_skill_list_matches_skill_folders() -> None:
    folders = {p.name for p in (REPO_ROOT / ".claude" / "skills").iterdir() if p.is_dir()}
    assert _agents_list("skills") == folders


def test_the_cli_reference_documents_every_command() -> None:
    parser = build_parser()
    sub = next(a for a in parser._actions if a.dest == "command")
    choices = sub.choices
    assert choices is not None
    text = (REPO_ROOT / "docs" / "reference" / "cli.md").read_text(encoding="utf-8")
    missing = [name for name in choices if f"`{name} " not in text and f"`{name}`" not in text]
    assert not missing, f"docs/reference/cli.md does not document: {missing}"
