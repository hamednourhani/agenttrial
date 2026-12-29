"""Read a suite folder into the plain bundle the flow compiler takes, and validate it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agenttrial.flow import CompiledFlow, CompileError, Problem, check_runs, compile_flow
from agenttrial.flowio.registry import default_registry
from agenttrial.flowio.yamlio import YamlProblem, load_file

CONFIG_DIRS = ("flows", "stages", "environments")
# Names a suite folder may not use: they belong to the blueprint, and `blueprint/` is where a
# frozen experiment keeps its copy of the blueprint.
BLUEPRINT_NAMES = (*CONFIG_DIRS, "blueprint.yaml", "blueprint")
SNAPSHOT_BLUEPRINT = "blueprint"


class LoadError(Exception):
    """The folder could not be read into a bundle; carries every problem found."""

    def __init__(self, problems: list[Problem]) -> None:
        self.problems = problems
        super().__init__("; ".join(str(p) for p in problems))


def _yaml_docs(folder: Path, where: str, problems: list[Problem]) -> dict[str, Any]:
    docs: dict[str, Any] = {}
    if not folder.is_dir():
        return docs
    for path in sorted(folder.glob("*.yml")):
        why = f"{where}/{path.name}: use the extension .yaml (a .yml file is not read)"
        problems.append(Problem("YAML", why))
    for path in sorted(folder.glob("*.yaml")):
        try:
            docs[path.stem] = load_file(path, f"{where}/{path.name}")
        except YamlProblem as exc:
            problems.append(Problem("YAML", str(exc)))
    return docs


def _data_files(root: Path, skip: tuple[str, ...], problems: list[Problem]) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        top = rel.parts[0]
        if top.startswith(".") or any(
            part.startswith(".") or part == "__pycache__" for part in rel.parts
        ):
            continue
        if path.is_symlink() and top not in skip:
            problems.append(
                Problem("FILE_UNSAFE", f"'{rel}' is a symbolic link; not allowed in a suite")
            )
            continue
        if top in skip or str(rel) in skip or path.is_dir():
            continue
        try:
            files[rel.as_posix()] = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            problems.append(Problem("FILE_UNSAFE", f"'{rel}' is not UTF-8 text"))
    return files


def _read_blueprint(folder: Path, bundle: dict[str, Any], problems: list[Problem]) -> None:
    """Fill the bundle's blueprint, flows, stages and environments from a blueprint folder."""
    if not (folder / "blueprint.yaml").is_file():
        why = f"'{folder.name}' is not a blueprint folder: it has no blueprint.yaml"
        problems.append(Problem("BLUEPRINT_MISSING", why))
        return
    try:
        bundle["blueprint"] = load_file(folder / "blueprint.yaml", "blueprint.yaml")
    except YamlProblem as exc:
        problems.append(Problem("YAML", str(exc)))
    for key in CONFIG_DIRS:
        bundle[key] = _yaml_docs(folder / key, f"blueprint/{key}", problems)


def read_bundle(suite_dir: Path, blueprint_dir: Path | None = None) -> dict[str, Any]:
    """Folder -> bundle. Raises LoadError listing every file problem at once.

    A suite folder is read with the blueprint folder it runs on. A frozen snapshot holds its
    own copy of the blueprint in `blueprint/`, so it is read without one.
    """
    root, problems = Path(suite_dir), []
    if not (root / "suite.yaml").is_file():
        raise LoadError([Problem("YAML", f"{root.name}: suite.yaml not found")])
    try:
        suite_doc = load_file(root / "suite.yaml", "suite.yaml")
    except YamlProblem as exc:
        problems.append(Problem("YAML", str(exc)))
        suite_doc = None
    frozen = blueprint_dir is None and (root / SNAPSHOT_BLUEPRINT / "blueprint.yaml").is_file()
    if blueprint_dir is None and not frozen:
        named = suite_doc.get("spec", {}).get("blueprint") if isinstance(suite_doc, dict) else None
        why = (
            f"this suite runs on the blueprint '{named}'; give the blueprint's folder"
            if named
            else "give the folder of the blueprint this suite runs on"
        )
        raise LoadError([*problems, Problem("BLUEPRINT_MISSING", why)])
    bundle: dict[str, Any] = {"suite": suite_doc, "arms": {}}
    if not frozen:
        for name in BLUEPRINT_NAMES:
            if (root / name).exists():
                why = (
                    f"'{name}' is in the suite folder, but how an experiment runs belongs to its "
                    "blueprint; move it to the blueprint"
                )
                problems.append(Problem("SUITE_HAS_FLOW", why))
    _read_blueprint(
        Path(blueprint_dir) if blueprint_dir is not None else root / SNAPSHOT_BLUEPRINT,
        bundle,
        problems,
    )
    bundle["files"] = _data_files(
        root,
        (*BLUEPRINT_NAMES, "suite.yaml", "treatments")
        if not frozen
        else (SNAPSHOT_BLUEPRINT, "suite.yaml", "treatments"),
        problems,
    )
    arms_dir = root / "treatments"
    for arm in sorted(p for p in arms_dir.iterdir() if p.is_dir()) if arms_dir.is_dir() else []:
        treatment = _yaml_docs(arm, f"treatments/{arm.name}", problems).get("treatment")
        bundle["arms"][arm.name] = {
            "treatment": treatment,
            "stages": _yaml_docs(arm / "stages", f"treatments/{arm.name}/stages", problems),
            "files": _data_files(arm, ("treatment.yaml", "stages"), problems),
        }
    if problems:
        raise LoadError(problems)
    return bundle


def read_arm(arm_dir: Path, name: str) -> dict[str, Any]:
    """One arm folder -> {treatment, stages, files}. Raises LoadError."""
    problems: list[Problem] = []
    treatment = _yaml_docs(arm_dir, f"arms/{name}", problems).get("treatment")
    arm = {
        "treatment": treatment,
        "stages": _yaml_docs(arm_dir / "stages", f"arms/{name}/stages", problems),
        "files": _data_files(arm_dir, ("treatment.yaml", "stages"), problems),
    }
    if problems:
        raise LoadError(problems)
    return arm


def validate_suite(
    suite_dir: Path, arm: str | None = None, blueprint_dir: Path | None = None
) -> tuple[CompiledFlow | None, list[Problem]]:
    """Everything `validate` reports: file problems and compile problems, never an exception."""
    try:
        bundle = read_bundle(suite_dir, blueprint_dir)
        flow = compile_flow(bundle, arm)
    except (LoadError, CompileError) as exc:
        return None, list(exc.problems)
    problems = check_runs(flow, default_registry())
    return (None, problems) if problems else (flow, [])
