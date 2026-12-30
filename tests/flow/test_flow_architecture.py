"""Architecture governance for src/agenttrial/flow: dependencies, layers, purity, size, honesty.

These tests read the source with `ast`; they are fast and need no other test suite.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

from agenttrial.flow import CHECKS, PREFLIGHT_CHECKS, RUNTIME_CHECKS, Environment, HostEnvironment
from stub_environment import StubEnvironment

ROOT = Path(__file__).resolve().parents[2]
FLOW = ROOT / "src/agenttrial/flow"
SRC = ROOT / "src/agenttrial"
TESTS = ROOT / "tests/flow"
MODULES = sorted(p for p in FLOW.glob("*.py"))

# Lower layers never import higher ones. Pure modules also import no I/O module.
LAYERS: dict[str, int] = {
    "errors": 0,
    "contract": 0,
    "paths": 0,
    "model": 0,
    "kinds": 1,
    "scrub": 1,
    "environment": 1,
    "state": 1,
    "process": 1,
    "arm": 2,
    "plan": 2,
    "recording": 2,
    "redact": 2,
    "options": 0,
    "snapshot": 2,
    "host": 2,
    "attempt": 2,
    "compile": 3,
    "preflight": 3,
    "stagerun": 3,
    "loops": 3,
    "runner": 4,
    "__init__": 5,
}
PURE = ("errors", "contract", "paths", "model", "kinds", "arm", "compile", "plan", "scrub")
IO_MODULES = {
    "os",
    "subprocess",
    "shutil",
    "pathlib",
    "socket",
    "urllib",
    "http",
    "time",
    "random",
    "secrets",
    "tempfile",
}
ENV_METHODS = ("check_run", "requirements", "prepare", "describe", "capabilities", "run")
MAX_MODULE_LINES = 430  # ratchet: lower it when runner.py is split, never raise it
MAX_FUNCTION_LINES = 60
BANNED_TERMS = (
    "direct_api",
    "local_git",
    "python_callable",
    "python_subprocess",
    "baseline_git",
    "python_ast",
    "openai",
    "anthropic",
    "deepseek",
    "gradle",
    "golang",
    "pytest",
    "docker",
)


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _imports(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


def test_the_package_exists_and_is_not_empty() -> None:
    assert {m.stem for m in MODULES} >= set(LAYERS)


def test_every_module_is_assigned_to_a_layer() -> None:
    assert {m.stem for m in MODULES} == set(LAYERS), "a new module needs a layer in LAYERS"


def test_flow_imports_only_the_standard_library_and_itself() -> None:
    for module in MODULES:
        for name in _imports(module):
            top = name.split(".")[0]
            assert top in sys.stdlib_module_names or name.startswith("agenttrial.flow"), (
                f"{module.name} imports {name}"
            )


def test_flow_does_not_reach_into_the_rest_of_agenttrial() -> None:
    for module in MODULES:
        assert not [
            n
            for n in _imports(module)
            if n.startswith("agenttrial") and not n.startswith("agenttrial.flow")
        ]


def test_only_the_io_layer_imports_the_flow_package() -> None:
    users = [
        p
        for p in SRC.rglob("*.py")
        if FLOW not in p.parents
        and (SRC / "flowio") not in p.parents
        and any(n.startswith("agenttrial.flow.") or n == "agenttrial.flow" for n in _imports(p))
    ]
    assert users == [], f"only flowio may use the flow core: {users}"


@pytest.mark.parametrize("module", MODULES, ids=lambda p: p.stem)
def test_layers_only_point_downwards(module: Path) -> None:
    mine = LAYERS[module.stem]
    for name in _imports(module):
        if name.startswith("agenttrial.flow."):
            target = name.split(".")[2]
            assert LAYERS[target] < mine, (
                f"{module.stem} (layer {mine}) imports {target} (layer {LAYERS[target]})"
            )
    if module.stem == "__init__":
        return
    # `from agenttrial.flow import x` inside a submodule would be a cycle through the package
    assert "agenttrial.flow" not in _imports(module)


@pytest.mark.parametrize("name", PURE)
def test_pure_modules_do_no_io_and_are_deterministic(name: str) -> None:
    tops = {i.split(".")[0] for i in _imports(FLOW / f"{name}.py")}
    assert not tops & IO_MODULES, (
        f"{name} must stay pure (it decides the frozen hash): {tops & IO_MODULES}"
    )


def test_no_adapter_vendor_or_tool_names_in_the_flow() -> None:
    for module in MODULES:
        text = module.read_text(encoding="utf-8").lower()
        for term in BANNED_TERMS:
            assert term not in text, (
                f"{module.name} names '{term}'; the flow is vendor-neutral (INV-03)"
            )


def test_unsafe_constructs_are_absent() -> None:
    for module in MODULES:
        for node in ast.walk(_tree(module)):
            if isinstance(node, ast.Call):
                fn = ast.unparse(node.func)
                assert fn not in {"print", "eval", "exec", "os.system"}, f"{module.name}: {fn}"
                for kw in node.keywords:
                    assert not (kw.arg == "shell" and getattr(kw.value, "value", False) is True), (
                        f"{module.name}: shell=True"
                    )
            if isinstance(node, ast.ExceptHandler):
                assert node.type is not None, f"{module.name}: bare except"


def test_no_checks_are_silenced() -> None:
    forbidden = (
        "no" + "qa",
        "type: " + "ignore",
        "pytest.mark." + "skip",
        "pytest.mark." + "xfail",
        "pytest." + "skip(",
    )
    for path in [*MODULES, *TESTS.glob("*.py")]:
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in text, f"{path.name} contains '{token}'"


def test_modules_and_functions_stay_small() -> None:
    for module in MODULES:
        assert len(module.read_text(encoding="utf-8").splitlines()) <= MAX_MODULE_LINES, (
            f"{module.name} is too long"
        )
        for node in ast.walk(_tree(module)):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                length = (node.end_lineno or node.lineno) - node.lineno + 1
                assert length <= MAX_FUNCTION_LINES, f"{module.name}:{node.name} has {length} lines"


def test_the_runner_is_blind_it_never_names_pass_or_fail() -> None:
    literals = {
        n.value
        for n in ast.walk(_tree(FLOW / "runner.py"))
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
    }
    assert not literals & {"pass", "fail"}, (
        "the phase 1 runner must not interpret results (decides is phase 2)"
    )


def test_the_runner_only_talks_to_environments_through_the_contract() -> None:
    imports = _imports(FLOW / "runner.py")
    assert not {"agenttrial.flow.host", "agenttrial.flow.process"} & imports


def test_environment_components_implement_the_contract() -> None:
    for component in (HostEnvironment, StubEnvironment):
        for method in ENV_METHODS:
            assert callable(getattr(component, method)), f"{component.__name__}.{method}"
    assert set(ENV_METHODS) <= set(vars(Environment))


def test_enforced_scopes_are_a_subset_of_the_known_scopes() -> None:
    assert HostEnvironment().capabilities().enforces == frozenset()
    assert StubEnvironment({}).capabilities().enforces <= {"read", "write"}


def test_every_code_in_the_source_is_declared_and_every_declared_code_is_used() -> None:
    text = "\n".join(m.read_text(encoding="utf-8") for m in MODULES)
    raised = set(re.findall(r'\.add\(\s*"([A-Z_]+)"', text)) | (
        {"SHAPE"} if "p.add(SHAPE" in text else set()
    )
    static = set(CHECKS) | set(PREFLIGHT_CHECKS)
    assert raised == static, (
        f"raised but undeclared, or declared but never raised: {raised ^ static}"
    )
    for code in RUNTIME_CHECKS:  # once in the declaration, at least once where it is raised
        assert text.count(code) >= 2, f"{code} is declared but never raised"
    for code in set(re.findall(r'"(RT_[A-Z_]+)"', text)):
        assert code in RUNTIME_CHECKS, f"{code} is used but not declared"


def test_every_check_code_is_asserted_by_a_test_that_is_not_this_file() -> None:
    corpus = "\n".join(
        p.read_text(encoding="utf-8")
        for p in TESTS.glob("test_*.py")
        if p.name != Path(__file__).name
    )
    for code in {*CHECKS, *PREFLIGHT_CHECKS, *RUNTIME_CHECKS}:
        assert re.search(rf"\b{code}\b", corpus), f"no test mentions {code}"


def test_scrubbing_findings_are_tested_through_their_kinds() -> None:
    corpus = (TESTS / "test_flow_runner_e2e.py").read_text(encoding="utf-8")
    for kind in ("secret", "canary", "local_path", "not_scanned"):
        assert kind in corpus


def test_every_v1_schema_has_an_owner_in_the_skeleton() -> None:
    owners = {
        "suite": "check_suite",
        "blueprint": "check_blueprint",
        "flow": "check_flow",
        "stage": "check_stage",
        "environment": "check_environment",
        "treatment": "check_treatment",
        "stage-result": "validate_result",
        "flow-state": "FlowState",
        "environment-container": None,  # owned by the container component, not in the skeleton
    }
    schemas = {p.name.split(".")[0] for p in (ROOT / "schemas").glob("*.schema.yaml")}
    assert schemas <= set(owners), f"a schema has no owner yet: {schemas - set(owners)}"
    source = "\n".join(m.read_text(encoding="utf-8") for m in MODULES)
    for schema, owner in owners.items():
        assert owner is None or owner in source, f"{schema} has no implementation ({owner})"


# The runner is blind: it runs the stages a flow names, in order, and knows no stage by name.
# What a stage is for lives in its own definition; a blueprint may use these words, the tool not.
_BLIND_WORDS = re.compile(
    r"\b(agents?|gates?|smoke|metrics?|providers?|llm|models? (?:name|id)|prompts?|briefs?)\b",
    re.IGNORECASE,
)


def test_the_tool_names_no_stage_and_no_stage_purpose() -> None:
    hits = []
    for path in sorted(SRC.rglob("*")):
        if path.suffix != ".py" or "__pycache__" in path.parts:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if _BLIND_WORDS.search(line):
                hits.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()[:80]}")
    assert not hits, "the runner must not name what a stage is for:\n" + "\n".join(hits)


def test_the_command_line_has_no_flag_that_changes_a_stage() -> None:
    from agenttrial.flowio.cli import build_parser

    parser = build_parser()
    sub = next(a for a in parser._actions if a.dest == "command")
    assert isinstance(sub.choices, dict)
    flags = {o for a in sub.choices["run"]._actions for o in a.option_strings}
    allowed = {
        "-h", "--help", "--runs-root", "--experiment", "--arm", "--treatment",
        "--run-id", "--tasks", "--fork-from", "--yes", "--max-tries", "--max-iters",
    }  # fmt: skip
    assert flags == allowed, f"unexpected run flags: {sorted(flags ^ allowed)}"
