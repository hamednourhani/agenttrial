"""Mechanical checks of the three user skills against the real tool.

The skills are suite-design, blueprint-design and run-experiment.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path

from agenttrial.flow import CHECKS
from agenttrial.flowio.cli import build_parser, main

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS_ROOT = REPO_ROOT / ".claude" / "skills"
SKILL_DIR = SKILLS_ROOT / "suite-design"
RUN_SKILL_DIR = SKILLS_ROOT / "run-experiment"
BLUEPRINT_SKILL_DIR = SKILLS_ROOT / "blueprint-design"
TEMPLATE_SUITE = SKILL_DIR / "templates" / "suite"
EXAMPLE = REPO_ROOT / "examples" / "starter"
STARTER = REPO_ROOT / "blueprints" / "starter"

# name -> (directory, expected number of steps, expected reference files)
SKILLS: dict[str, tuple[Path, int, set[str]]] = {
    "suite-design": (
        SKILL_DIR,
        7,
        {
            "arms-context-and-models.md",
            "experiment-design.md",
            "scenario-writing.md",
            "task-splitting.md",
            "validate-errors.md",
        },
    ),
    "run-experiment": (
        RUN_SKILL_DIR,
        5,
        {"commands.md", "interpreting-results.md", "monitoring-and-triage.md"},
    ),
    "blueprint-design": (
        BLUEPRINT_SKILL_DIR,
        6,
        {"adjusting-a-blueprint.md", "blueprint-catalog.md", "creating-a-blueprint.md"},
    ),
}

_INLINE_CMD_RE = re.compile(r"`(agenttrial [^`]+)`")
_FENCED_BASH_RE = re.compile(r"```(?:bash|sh)\n(.*?)\n```", re.DOTALL)
_PLACEHOLDER_RE = re.compile(r"<[A-Za-z0-9_.-]+>")
_DOC_CODE_RE = re.compile(r"^\|\s*`([A-Z_]+)`\s*\|", re.MULTILINE)

_VENDOR_DENYLIST = (
    "bash tool",
    "read tool",
    "edit tool",
    "write tool",
    "grep tool",
    "glob tool",
    "task tool",
    "agent tool",
    "subagent",
    "slash command",
    "mcp server",
)

_INTERACTION_CONTRACT = (
    "tell, do not ask",
    "discover before asking",
    "ask only what is critical",
    "decide and disclose",
    "never ask twice",
    "never hide problems",
    "never ask for, print",
    "keep it short and plain",
)

_REQUIRED_TOPICS: dict[str, tuple[str, ...]] = {
    "suite-design": (
        "understand and crunch",
        "coverage table",
        "decided for you",
        "suite folder",
        "results folder",
        "always ask",
        "--max-tries 1",
        "scratch",
        "run-experiment",
        "provider and model",
        "say nothing about the results",
        "no flow of your own? start from a blueprint",
        "just trying it? start here (no interview)",
        "blueprint-design",
    ),
    "run-experiment": (
        "the one spend gate",
        "start?",
        "one type of run at a time",
        "stall",
        "resume",
        "agenttrial report",
        "analyzing-runs",
        "invalid",
        "results folder",
        "--yes",
        "if nothing will be spent",
        "blueprint-design",
    ),
    "blueprint-design": (
        "examples, not requirements",
        "do you accept this, do you want to know more, or do you want to create your own?",
        "pick one, say what and why, then one question",
        "start of its own loop",
        "agenttrial validate",
        "agenttrial inspect",
        "blueprint lines",
        "never ask the user to choose between blueprints by name",
    ),
}


def _parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    assert lines and lines[0].strip() == "---", "SKILL.md must start with YAML frontmatter"
    end_idx = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    assert end_idx is not None, "SKILL.md frontmatter must be closed with ---"
    data: dict[str, str] = {}
    for raw in lines[1:end_idx]:
        assert ":" in raw, f"invalid frontmatter line: {raw!r}"
        key, value = raw.split(":", 1)
        data[key.strip()] = value.strip()
    return data


def _subcommands() -> dict[str, set[str]]:
    """Subcommand name -> the option strings it accepts."""
    parser = build_parser()
    sub = next(a for a in parser._actions if a.dest == "command")
    choices = sub.choices
    assert isinstance(choices, dict)
    return {
        name: {o for a in p._actions for o in a.option_strings if o.startswith("--")}
        for name, p in choices.items()
    }


def test_skill_frontmatter_steps_and_line_budgets() -> None:
    for name, (skill_dir, step_count, expected_refs) in SKILLS.items():
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = _parse_frontmatter(text)
        assert set(frontmatter.keys()) == {"name", "description"}
        assert frontmatter["name"] == name
        assert len(frontmatter["description"]) > 0

        assert len(text.splitlines()) <= 300, f"{name} SKILL.md is too long"
        steps = re.findall(r"^## Step (\d+): .+$", text, flags=re.MULTILINE)
        assert [int(n) for n in steps] == list(range(1, step_count + 1)), name
        assert "## Maintaining this skill" in text, name
        assert "**Verification status:**" in text, name

        ref_files = sorted((skill_dir / "references").glob("*.md"))
        assert {f.name for f in ref_files} == expected_refs, name
        for ref_file in ref_files:
            lines = ref_file.read_text(encoding="utf-8").splitlines()
            assert len(lines) <= 150, f"{ref_file.name} is too long ({len(lines)})"


def test_skills_have_no_vendor_tool_names_or_features() -> None:
    md_files = sorted(SKILLS_ROOT.rglob("*.md"))
    assert md_files
    for md_file in md_files:
        lower = md_file.read_text(encoding="utf-8").lower()
        for banned in _VENDOR_DENYLIST:
            assert banned not in lower, f"{md_file.relative_to(REPO_ROOT)} contains {banned!r}"


def test_skill_agenttrial_commands_use_real_commands_and_flags() -> None:
    commands = _subcommands()
    checked = 0
    for md_file in sorted(SKILLS_ROOT.rglob("*.md")):
        text = md_file.read_text(encoding="utf-8")
        raw: list[str] = [m.group(1) for m in _INLINE_CMD_RE.finditer(text)]
        for block in _FENCED_BASH_RE.finditer(text):
            joined = re.sub(r"\\\n\s*", " ", block.group(1))
            lines = [ln.strip() for ln in joined.splitlines()]
            raw += [ln for ln in lines if ln.startswith("agenttrial ")]
        for cmd in raw:
            tokens = shlex.split(_PLACEHOLDER_RE.sub("value", cmd))[1:]
            if not tokens or tokens[0] in ("--version", "--help", "--json"):
                continue
            assert tokens[0] in commands, f"{md_file.name}: unknown command in {cmd!r}"
            for flag in (t.split("=")[0] for t in tokens if t.startswith("--")):
                ok = flag in commands[tokens[0]] or flag == "--help"
                assert ok, f"{md_file.name}: {tokens[0]} has no flag {flag} ({cmd!r})"
            checked += 1
    assert checked >= 20, f"Expected many commands in the skills, found {checked}"


def test_the_template_suite_is_the_example_and_validates() -> None:
    def files(root: Path) -> dict[str, bytes]:
        return {
            p.relative_to(root).as_posix(): p.read_bytes()
            for p in sorted(root.rglob("*"))
            if p.is_file() and p.name != "README.md"
        }

    assert files(TEMPLATE_SUITE) == files(EXAMPLE)
    assert main(["validate", str(TEMPLATE_SUITE), "--blueprint", str(STARTER)]) == 0


def test_validate_errors_table_lists_every_check_code() -> None:
    text = (SKILL_DIR / "references" / "validate-errors.md").read_text(encoding="utf-8")
    documented = set(_DOC_CODE_RE.findall(text))
    assert documented == set(CHECKS), (
        f"missing: {sorted(set(CHECKS) - documented)}; stale: {sorted(documented - set(CHECKS))}"
    )


def test_skills_follow_the_interaction_contract_and_cover_user_decisions() -> None:
    for name, (skill_dir, _count, _refs) in SKILLS.items():
        lower = (skill_dir / "SKILL.md").read_text(encoding="utf-8").lower()
        for phrase in _INTERACTION_CONTRACT:
            assert phrase in lower, f"{name}: missing interaction rule {phrase!r}"
        for topic in _REQUIRED_TOPICS[name]:
            assert topic in lower, f"{name}: missing required topic {topic!r}"


def test_skills_mention_every_cli_command_and_run_flag() -> None:
    commands = _subcommands()
    corpus = "\n".join(md.read_text(encoding="utf-8") for md in sorted(SKILLS_ROOT.rglob("*.md")))
    for command in commands:
        assert f"agenttrial {command}" in corpus, f"skills never mention `agenttrial {command}`"
    missing = sorted(flag for flag in commands["run"] if flag != "--help" and flag not in corpus)
    assert not missing, f"skills never mention run flags: {missing}"


def test_skills_link_each_other_and_share_one_brief_template() -> None:
    suite_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    run_text = (RUN_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert "../run-experiment/SKILL.md" in suite_text
    assert "../suite-design/SKILL.md" in run_text
    assert "../suite-design/templates/EXPERIMENT.md" in run_text
    assert (SKILL_DIR / "templates" / "EXPERIMENT.md").is_file()
    assert not (RUN_SKILL_DIR / "templates" / "EXPERIMENT.md").exists()
    blueprint_text = (BLUEPRINT_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert (
        "../suite-design/SKILL.md" in blueprint_text
        and "../run-experiment/SKILL.md" in blueprint_text
    )
    assert "../blueprint-design/SKILL.md" in suite_text
    assert "../blueprint-design/SKILL.md" in run_text
