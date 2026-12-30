"""The strict YAML loader, the folder reader and `validate` on the example suite."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from agenttrial.flowio.bundle import LoadError, read_bundle, validate_suite
from agenttrial.flowio.yamlio import YamlProblem, load_text

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "schemas/examples/orders-go"
BLUEPRINT = ROOT / "schemas/examples/orders-go-blueprint"
SCHEMAS = ROOT / "schemas"


def test_plain_yaml_loads() -> None:
    assert load_text("a: 1\nb: [x, y]\nc: true\n") == {"a": 1, "b": ["x", "y"], "c": True}


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("a: 1\na: 2\n", "duplicate key"),
        ("a: &x 1\nb: *x\n", "anchors and aliases"),
        ("a: !!python/object:os.system x\n", "could not determine a constructor"),
        ("a: [unclosed\n", "line"),
    ],
)
def test_bad_yaml_is_refused_with_a_reason(text: str, reason: str) -> None:
    with pytest.raises(YamlProblem, match=reason):
        load_text(text, "file.yaml")


def test_yaml_one_one_booleans_stay_text() -> None:
    doc = load_text("when: [on, off]\nname: no\nflag: yes\nreal: true\n")
    assert doc == {"when": ["on", "off"], "name": "no", "flag": "yes", "real": True}


def test_the_example_suite_reads_and_every_arm_compiles() -> None:
    for arm in (None, "plain", "model-b", "with-rubric", "with-canary"):
        flow, problems = validate_suite(EXAMPLE, arm, BLUEPRINT)
        assert problems == [] and flow is not None, (arm, problems)
    flow, _ = validate_suite(EXAMPLE, "with-rubric", BLUEPRINT)
    assert (
        flow is not None
        and "rubric" in next(e for e in flow.entries if e.stage == "acceptance").read
    )


def test_validate_reports_file_and_compile_problems_without_raising(tmp_path: Path) -> None:
    (tmp_path / "suite.yaml").write_text("kind: Suite\nversion: v2\nname: x\nspec: {a: 1, a: 2}\n")
    flow, problems = validate_suite(tmp_path, None, BLUEPRINT)
    assert flow is None and problems[0].code == "YAML"
    flow, problems = validate_suite(tmp_path / "missing")
    assert flow is None and "suite.yaml not found" in problems[0].message


def test_symlinks_and_binary_files_are_refused(tmp_path: Path) -> None:
    suite = tmp_path / "s"
    suite.mkdir()
    (suite / "suite.yaml").write_text("kind: Suite\nversion: v2\nname: s\nspec: {}\n")
    (suite / "blob.bin").write_bytes(b"\xff\xfe\x00")
    (suite / "link").symlink_to(tmp_path)
    with pytest.raises(LoadError) as caught:
        read_bundle(suite, BLUEPRINT)
    assert {p.code for p in caught.value.problems} == {"FILE_UNSAFE"}
    assert len(caught.value.problems) == 2


def _schema_for(doc: dict, name: str) -> dict:
    return yaml.safe_load((SCHEMAS / f"{name}.schema.yaml").read_text(encoding="utf-8"))


def test_example_files_match_their_yaml_schemas() -> None:
    kinds = {
        "Suite": "suite",
        "Blueprint": "blueprint",
        "Flow": "flow",
        "Stage": "stage",
        "Environment": "environment",
        "Treatment": "treatment",
    }
    checked = 0
    paths = [EXAMPLE / "suite.yaml", BLUEPRINT / "blueprint.yaml"]
    for folder in ("flows", "stages", "environments"):
        paths += sorted((BLUEPRINT / folder).glob("*.yaml"))
    paths += sorted((EXAMPLE / "treatments").glob("*/treatment.yaml"))
    paths += sorted((EXAMPLE / "treatments").glob("*/stages/*.yaml"))
    for path in paths:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        schema = _schema_for(doc, kinds[doc["kind"]])
        errors = list(Draft202012Validator(schema).iter_errors(doc))
        assert errors == [], (path.name, [e.message for e in errors])
        checked += 1
    assert checked >= 14


def test_cache_folders_are_ignored(tmp_path: Path) -> None:
    suite = tmp_path / "s"
    shutil.copytree(EXAMPLE, suite)
    (suite / "__pycache__").mkdir()
    (suite / "__pycache__" / "x.pyc").write_bytes(b"\xff\xfe\x00")
    flow, problems = validate_suite(suite, None, BLUEPRINT)
    assert not problems
    assert flow is not None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a: 1:30", "1:30"),
        ("a: 012", 12),
        ("a: 2024-01-01", "2024-01-01"),
        ("a: 0x1F", 31),
        ("a: 1.5", 1.5),
        ("a: yes", "yes"),
        ("a: true", True),
    ],
)
def test_yaml_scalars_follow_the_one_two_core_rules(text: str, expected: object) -> None:
    assert load_text(text)["a"] == expected


def test_a_yml_file_is_a_problem_not_silently_ignored(tmp_path: Path) -> None:
    suite = tmp_path / "s"
    shutil.copytree(EXAMPLE, suite)
    blueprint = tmp_path / "bp"
    shutil.copytree(BLUEPRINT, blueprint)
    (blueprint / "stages" / "extra.yml").write_text("kind: Stage\n", encoding="utf-8")
    _, problems = validate_suite(suite, None, blueprint)
    assert any(".yml" in p.message for p in problems)
