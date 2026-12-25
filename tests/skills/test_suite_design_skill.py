"""Automated verification tests for the vendor-agnostic suite-design skill (Step 9)."""

from __future__ import annotations

import json
import re
import shlex
import shutil
from pathlib import Path

from agenttrial.cli import build_parser, main
from agenttrial.core.validator import validate_suite

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS_ROOT = REPO_ROOT / ".claude" / "skills"
SKILL_DIR = SKILLS_ROOT / "suite-design"
SKILL_MD = SKILL_DIR / "SKILL.md"
REFERENCES_DIR = SKILL_DIR / "references"
RUN_SKILL_DIR = SKILLS_ROOT / "run-experiment"

# name -> (directory, expected number of stages, expected reference files)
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
}
TEMPLATE_SUITE = SKILL_DIR / "templates" / "suite"
MINIMAL_V1 = REPO_ROOT / "examples" / "minimal-v1"
VALIDATOR_PY = REPO_ROOT / "src" / "agenttrial" / "core" / "validator.py"
VALIDATE_ERRORS_MD = REFERENCES_DIR / "validate-errors.md"

_INLINE_CMD_RE = re.compile(r"`(agenttrial [^`]+)`")
_FENCED_BASH_RE = re.compile(r"```(?:bash|sh)\n(.*?)\n```", re.DOTALL)
_PLACEHOLDER_RE = re.compile(r"<[A-Za-z0-9_-]+>")
_DOC_CODE_RE = re.compile(r"^\|\s*`(E_[A-Z0-9_]+)`\s*\|", re.MULTILINE)
_VALIDATOR_CODE_RE = re.compile(r'code="(E_[A-Z0-9_]+)"')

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


def _parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    assert lines and lines[0].strip() == "---", "SKILL.md must start with YAML frontmatter"
    end_idx = next(
        (i for i in range(1, len(lines)) if lines[i].strip() == "---"),
        None,
    )
    assert end_idx is not None, "SKILL.md frontmatter must be closed with ---"
    data: dict[str, str] = {}
    for raw in lines[1:end_idx]:
        assert ":" in raw, f"invalid frontmatter line: {raw!r}"
        key, value = raw.split(":", 1)
        data[key.strip()] = value.strip()
    return data


def _copy_minimal_suite(dst: Path) -> Path:
    shutil.copytree(MINIMAL_V1, dst)
    return dst


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _trigger_error_code(code: str, tmp_path: Path) -> set[str]:
    case_dir = tmp_path / code.lower()
    if code == "E_SUITE_DIR_MISSING":
        result = validate_suite(case_dir / "missing")
        return {issue.code for issue in result.issues}

    suite_dir = _copy_minimal_suite(case_dir)
    manifest_path = suite_dir / "suite.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if code == "E_PATH_ESCAPE":
        manifest["standing_brief"] = "../outside.md"
        _write_json(manifest_path, manifest)
    elif code == "E_MISSING_MANIFEST":
        manifest_path.unlink()
    elif code == "E_SCHEMA_INVALID":
        manifest["unexpected_key"] = True
        _write_json(manifest_path, manifest)
    elif code == "E_MISSING_STANDING_BRIEF":
        (suite_dir / "standing_brief.md").unlink()
    elif code == "E_MISSING_TASKS_DIR":
        shutil.rmtree(suite_dir / "tasks")
    elif code == "E_INVALID_TASK_ID":
        (suite_dir / "tasks" / "bad name!.md").write_text("# Invalid\n", encoding="utf-8")
    elif code == "E_NO_TASKS":
        for task_file in (suite_dir / "tasks").glob("*.md"):
            task_file.unlink()
    elif code == "E_MISSING_SCENARIOS_DIR":
        shutil.rmtree(suite_dir / "scenarios")
    elif code == "E_PAIRING_MISMATCH":
        (suite_dir / "tasks" / "task_03.md").write_text("# Extra task\n", encoding="utf-8")
    elif code == "E_TASK_ID_MISMATCH":
        sc_path = suite_dir / "scenarios" / "task_01.json"
        sc_data = json.loads(sc_path.read_text(encoding="utf-8"))
        sc_data["task_id"] = "task_99"
        _write_json(sc_path, sc_data)
    elif code == "E_DUPLICATE_SCENARIO_ID":
        sc_path = suite_dir / "scenarios" / "task_01.json"
        sc_data = json.loads(sc_path.read_text(encoding="utf-8"))
        sc_data["scenarios"].append(sc_data["scenarios"][0])
        _write_json(sc_path, sc_data)
    elif code == "E_INVALID_SUPERSEDES":
        sc_path = suite_dir / "scenarios" / "task_02.json"
        sc_data = json.loads(sc_path.read_text(encoding="utf-8"))
        sc_data["scenarios"][0]["supersedes"] = ["task_01:does_not_exist"]
        _write_json(sc_path, sc_data)
    elif code == "E_HOOK_SPEC":
        manifest["gate"]["invariant_hook"] = "hooks.py"
        _write_json(manifest_path, manifest)
    elif code == "E_HOOK_MISSING":
        manifest["gate"]["invariant_hook"] = "hooks.py:audit_invariants"
        _write_json(manifest_path, manifest)
    elif code == "E_HOOK_SYNTAX":
        (suite_dir / "hooks.py").write_text("def broken(:\n", encoding="utf-8")
        manifest["gate"]["invariant_hook"] = "hooks.py:audit_invariants"
        _write_json(manifest_path, manifest)
    elif code == "E_HOOK_FUNC_MISSING":
        (suite_dir / "hooks.py").write_text("def other_fn(system, ctx):\n    return []\n")
        manifest["gate"]["invariant_hook"] = "hooks.py:audit_invariants"
        _write_json(manifest_path, manifest)
    elif code == "E_UNKNOWN_ADAPTER":
        manifest["metrics"] = [{"type": "no_such_metrics"}]
        _write_json(manifest_path, manifest)
    elif code == "E_ADAPTER_CONFIG_INVALID":
        manifest["gate"]["timeout_seconds"] = "not-an-int"
        _write_json(manifest_path, manifest)
    elif code == "E_HOOK_NOT_CONFIGURED":
        sc_path = suite_dir / "scenarios" / "task_01.json"
        sc_data = json.loads(sc_path.read_text(encoding="utf-8"))
        sc_data["scenarios"][0]["run_hook"] = True
        _write_json(sc_path, sc_data)
    elif code == "E_REPEAT_PLACEHOLDER":
        sc_path = suite_dir / "scenarios" / "task_01.json"
        sc_data = json.loads(sc_path.read_text(encoding="utf-8"))
        sc_data["scenarios"][0]["steps"][0]["request"] = {"op": "create", "id": "ITEM-{i}"}
        _write_json(sc_path, sc_data)
    else:
        msg = f"Unhandled validator error code in negative fixture: {code}"
        raise AssertionError(msg)

    from agenttrial.cli import _build_default_registry

    result = validate_suite(suite_dir, adapter_registry=_build_default_registry())
    return {issue.code for issue in result.issues}


def test_skill_frontmatter_stages_and_line_budgets() -> None:
    for name, (skill_dir, stage_count, expected_refs) in SKILLS.items():
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = _parse_frontmatter(text)
        assert set(frontmatter.keys()) == {"name", "description"}
        assert frontmatter["name"] == name
        assert len(frontmatter["description"]) > 0

        lines = text.splitlines()
        assert len(lines) <= 300, f"{name} SKILL.md exceeds 300 lines ({len(lines)})"

        stage_matches = re.findall(r"^## Step (\d+): .+$", text, flags=re.MULTILINE)
        assert [int(n) for n in stage_matches] == list(range(1, stage_count + 1)), name
        assert "## Maintaining this skill" in text, name
        assert "**Verification status:**" in text, name
        assert "not yet verified" not in text.lower(), name

        ref_files = sorted((skill_dir / "references").glob("*.md"))
        assert {f.name for f in ref_files} == expected_refs, name
        for ref_file in ref_files:
            ref_lines = ref_file.read_text(encoding="utf-8").splitlines()
            assert len(ref_lines) <= 150, f"{ref_file.name} exceeds 150 lines ({len(ref_lines)})"


def test_skill_has_no_vendor_tool_names_or_features() -> None:
    md_files = sorted(SKILLS_ROOT.rglob("*.md"))
    assert md_files
    for md_file in md_files:
        lower = md_file.read_text(encoding="utf-8").lower()
        for banned in _VENDOR_DENYLIST:
            assert banned not in lower, f"{md_file.relative_to(REPO_ROOT)} contains {banned!r}"


def test_skill_agenttrial_commands_parse_with_real_cli() -> None:
    parser = build_parser()
    parser.exit_on_error = False

    checked = 0
    for md_file in sorted(SKILLS_ROOT.rglob("*.md")):
        text = md_file.read_text(encoding="utf-8")
        raw_commands: list[str] = []
        for match in _INLINE_CMD_RE.finditer(text):
            raw_commands.append(match.group(1))
        for block in _FENCED_BASH_RE.finditer(text):
            joined = re.sub(r"\\\n\s*", " ", block.group(1))
            for line in joined.splitlines():
                stripped = line.strip()
                if stripped.startswith("agenttrial "):
                    raw_commands.append(stripped)

        for cmd in raw_commands:
            if "--help" in cmd:
                continue
            normalized = _PLACEHOLDER_RE.sub("placeholder_val", cmd)
            tokens = shlex.split(normalized)[1:]
            if not tokens:
                continue
            parsed = parser.parse_args(tokens)
            assert parsed.command is not None, f"{md_file.name}: {cmd}"
            checked += 1

    assert checked >= 25, f"Expected at least 8 CLI commands in skill docs, found {checked}"


def test_template_suite_byte_identical_to_minimal_v1_and_validates() -> None:
    expected_files = {
        p.relative_to(MINIMAL_V1).as_posix(): p.read_bytes()
        for p in sorted(MINIMAL_V1.rglob("*"))
        if p.is_file()
    }
    actual_files = {
        p.relative_to(TEMPLATE_SUITE).as_posix(): p.read_bytes()
        for p in sorted(TEMPLATE_SUITE.rglob("*"))
        if p.is_file()
    }
    assert actual_files == expected_files

    result = validate_suite(TEMPLATE_SUITE)
    assert result.valid is True, result.issues
    assert result.suite_id == "minimal-v1"
    assert list(result.task_ids) == ["task_01", "task_02"]


def test_validate_errors_table_complete_both_ways(tmp_path: Path) -> None:
    doc_codes = set(_DOC_CODE_RE.findall(VALIDATE_ERRORS_MD.read_text(encoding="utf-8")))
    validator_codes = set(_VALIDATOR_CODE_RE.findall(VALIDATOR_PY.read_text(encoding="utf-8")))

    assert doc_codes == validator_codes, (
        f"Mismatch between validate-errors.md and validator.py: "
        f"only_in_doc={sorted(doc_codes - validator_codes)}, "
        f"only_in_validator={sorted(validator_codes - doc_codes)}"
    )

    for code in sorted(validator_codes):
        emitted = _trigger_error_code(code, tmp_path)
        assert code in emitted, f"Fixture for {code} emitted {sorted(emitted)} instead"


def test_template_suite_reference_and_mutant_workflow_via_stub(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"

    ref_code = main(
        [
            "run",
            "--suite",
            str(TEMPLATE_SUITE),
            "--experiment-id",
            "exp_skill_ref",
            "--arm",
            "reference",
            "--runs-root",
            str(runs_root),
            "--agent",
            "stub",
            "--stub-script",
            str(TEMPLATE_SUITE / "stub_script.json"),
        ]
    )
    assert ref_code == 0

    mutant_payload = json.loads((TEMPLATE_SUITE / "stub_script.json").read_text(encoding="utf-8"))
    task_02_code = mutant_payload["tasks"][1]["files"]["app/__init__.py"]
    assert 'if new_qty < 0:\n                return _err("NEGATIVE_QTY"' in task_02_code
    mutant_payload["tasks"][1]["files"]["app/__init__.py"] = task_02_code.replace(
        "if new_qty < 0:",
        "if False:",
        1,
    )
    mutant_script = tmp_path / "mutant_stub.json"
    _write_json(mutant_script, mutant_payload)

    mutant_code = main(
        [
            "run",
            "--suite",
            str(TEMPLATE_SUITE),
            "--experiment-id",
            "exp_skill_mutant",
            "--arm",
            "mutant",
            "--runs-root",
            str(runs_root),
            "--agent",
            "stub",
            "--stub-script",
            str(mutant_script),
            "--max-iters",
            "1",
        ]
    )
    assert mutant_code == 6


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
        "--max-iters 1",
        "scratch",
        "run-experiment",
        "provider and model",
        "say nothing about the results",
    ),
    "run-experiment": (
        "the one spend gate",
        "start?",
        "not remembered",
        "one type of run at a time",
        "stall",
        "resume",
        "agenttrial report",
        "--log-http",
        "agenttrial guide analysis",
        "invalid",
        "results folder",
    ),
}


def test_skills_follow_the_interaction_contract_and_cover_user_decisions() -> None:
    for name, (skill_dir, _count, _refs) in SKILLS.items():
        lower = (skill_dir / "SKILL.md").read_text(encoding="utf-8").lower()
        for phrase in _INTERACTION_CONTRACT:
            assert phrase in lower, f"{name}: missing interaction rule {phrase!r}"
        for topic in _REQUIRED_TOPICS[name]:
            assert topic in lower, f"{name}: missing required topic {topic!r}"


def test_skills_mention_every_cli_command_and_run_flag() -> None:
    parser = build_parser()
    sub_action = next(a for a in parser._actions if a.dest == "command")  # noqa: SLF001
    choices = sub_action.choices
    assert isinstance(choices, dict)

    corpus = "\n".join(
        md.read_text(encoding="utf-8") for md in sorted(SKILLS_ROOT.rglob("*.md"))
    )
    for command in choices:
        assert f"agenttrial {command}" in corpus, f"skills never mention `agenttrial {command}`"

    run_parser = choices["run"]
    flags = {
        opt
        for action in run_parser._actions  # noqa: SLF001
        for opt in action.option_strings
        if opt.startswith("--") and opt != "--help"
    }
    missing = sorted(flag for flag in flags if flag not in corpus)
    assert not missing, f"skills never mention run flags: {missing}"


def test_skills_link_each_other_and_share_one_brief_template() -> None:
    suite_text = SKILL_MD.read_text(encoding="utf-8")
    run_text = (RUN_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert "../run-experiment/SKILL.md" in suite_text
    assert "../suite-design/SKILL.md" in run_text
    assert "../suite-design/templates/EXPERIMENT.md" in run_text
    assert (SKILL_DIR / "templates" / "EXPERIMENT.md").is_file()
    assert not (RUN_SKILL_DIR / "templates" / "EXPERIMENT.md").exists()
