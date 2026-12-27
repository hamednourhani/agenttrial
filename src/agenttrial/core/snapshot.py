"""Suite resolution, deterministic directory hashing, and atomic snapshot creation."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from agenttrial.core.models import ProvenanceSpec, SuiteSpec, SuiteValidationResult
from agenttrial.core.schemas import SchemaRegistry
from agenttrial.core.validator import resolve_contained_path, validate_suite

_EXPERIMENT_GITIGNORE = ".workspaces/\n.locks/\n.logs/\n"


class ExperimentExistsError(FileExistsError):
    """Raised when creating an experiment ID whose directory already exists."""


class DirtySuiteError(RuntimeError):
    """Raised when ``--require-clean`` is set and the source suite git tree is dirty."""


class SuiteResolutionError(ValueError):
    """Raised when a Suite Pack fails validation during resolution."""

    def __init__(self, result: SuiteValidationResult) -> None:
        self.result = result
        summary = "; ".join(f"{issue.path}: {issue.message}" for issue in result.issues)
        super().__init__(f"Suite validation failed: {summary}")


class SnapshotIncompleteError(FileNotFoundError):
    """Raised when ``snapshot/`` or ``snapshot/provenance.json`` is missing."""


class SnapshotIntegrityError(RuntimeError):
    """Raised when snapshot files do not match the SHA-256 in ``provenance.json``."""


@dataclass(frozen=True)
class ResolvedSuite:
    """Validated Suite Pack paired with source git provenance metadata."""

    suite_dir: Path
    suite: SuiteSpec
    task_ids: tuple[str, ...]
    git_commit: str | None
    git_dirty: bool | None


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compute_directory_sha256(
    directory: Path,
    *,
    exclude: frozenset[str] = frozenset({"provenance.json"}),
) -> str:
    """Compute SHA-256 over ``sorted(relpath + '\\0' + file_sha256)`` for files in ``directory``."""
    entries: list[str] = []
    for file_path in sorted(p for p in directory.rglob("*") if p.is_file()):
        rel = file_path.relative_to(directory).as_posix()
        if rel in exclude:
            continue
        entries.append(f"{rel}\0{_file_sha256(file_path)}")
    digest = hashlib.sha256()
    for entry in sorted(entries):
        digest.update(entry.encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def _probe_git_info(suite_dir: Path) -> tuple[str | None, bool | None]:
    inside = subprocess.run(
        ["git", "-C", str(suite_dir), "rev-parse", "--is-inside-work-tree"],
        check=False,
        capture_output=True,
        text=True,
    )
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return None, None

    head = subprocess.run(
        ["git", "-C", str(suite_dir), "rev-parse", "HEAD"],
        check=False,
        capture_output=True,
        text=True,
    )
    commit = head.stdout.strip() if head.returncode == 0 and head.stdout.strip() else None

    status = subprocess.run(
        ["git", "-C", str(suite_dir), "status", "--porcelain"],
        check=False,
        capture_output=True,
        text=True,
    )
    dirty = bool(status.stdout.strip()) if status.returncode == 0 else None
    return commit, dirty


def _copy_contained_file(source_root: Path, rel_path: str, dest_root: Path) -> None:
    src = resolve_contained_path(source_root, rel_path)
    dst = dest_root / rel_path
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def _copy_contained_dir(source_root: Path, rel_dir: str, dest_root: Path) -> None:
    src_dir = resolve_contained_path(source_root, rel_dir)
    for item in sorted(src_dir.rglob("*")):
        if not item.is_file():
            continue
        if "__pycache__" in item.parts or item.suffix == ".pyc":
            continue
        rel = item.relative_to(source_root.resolve()).as_posix()
        _copy_contained_file(source_root, rel, dest_root)


class SuiteResolver:
    """Validate a local Suite Pack directory and capture its git cleanliness metadata."""

    def __init__(self, registry: SchemaRegistry | None = None) -> None:
        self._registry = registry if registry is not None else SchemaRegistry()

    def resolve(self, suite_dir: Path, *, require_clean: bool = False) -> ResolvedSuite:
        """Resolve and validate ``suite_dir``, optionally requiring a clean git tree."""
        resolved_dir = suite_dir.resolve()
        validation = validate_suite(resolved_dir, registry=self._registry)
        if not validation.valid or validation.suite is None:
            raise SuiteResolutionError(validation)
        git_commit, git_dirty = _probe_git_info(resolved_dir)
        if require_clean and git_dirty is True:
            msg = f"Source suite tree is dirty and --require-clean was specified: {resolved_dir}"
            raise DirtySuiteError(msg)
        return ResolvedSuite(
            suite_dir=resolved_dir,
            suite=validation.suite,
            task_ids=validation.task_ids,
            git_commit=git_commit,
            git_dirty=git_dirty,
        )


class Snapshotter:
    """Create experiment directories atomically and verify frozen snapshot integrity."""

    def __init__(self, registry: SchemaRegistry | None = None) -> None:
        self._registry = registry if registry is not None else SchemaRegistry()

    def create_experiment_dir(self, runs_root: Path, experiment_id: str) -> Path:
        """Atomically create ``<runs_root>/<experiment_id>`` with a local ``.gitignore``."""
        runs_root.mkdir(parents=True, exist_ok=True)
        experiment_dir = runs_root / experiment_id
        try:
            experiment_dir.mkdir(exist_ok=False)
        except FileExistsError as exc:
            msg = f"Experiment {experiment_id!r} already exists under runs root"
            raise ExperimentExistsError(msg) from exc
        (experiment_dir / ".gitignore").write_text(_EXPERIMENT_GITIGNORE, encoding="utf-8")
        return experiment_dir

    def create_snapshot(
        self,
        resolved: ResolvedSuite,
        experiment_dir: Path,
        experiment_id: str,
        *,
        runner_version: str,
        runner_git_commit: str | None,
    ) -> ProvenanceSpec:
        """Copy runtime suite files into ``snapshot/`` atomically and write ``provenance.json``."""
        snapshot_dir = experiment_dir / "snapshot"
        tmp_dir = Path(tempfile.mkdtemp(dir=experiment_dir, prefix=".snapshot."))
        try:
            _copy_contained_file(resolved.suite_dir, "suite.json", tmp_dir)
            if resolved.suite.standing_brief is not None:
                _copy_contained_file(resolved.suite_dir, resolved.suite.standing_brief, tmp_dir)
            _copy_contained_dir(resolved.suite_dir, resolved.suite.tasks_dir, tmp_dir)

            scenarios_dir = resolved.suite.gate.config.get("scenarios_dir")
            if isinstance(scenarios_dir, str):
                _copy_contained_dir(resolved.suite_dir, scenarios_dir, tmp_dir)

            invariant_hook = resolved.suite.gate.config.get("invariant_hook")
            if isinstance(invariant_hook, str) and ":" in invariant_hook:
                hook_rel = invariant_hook.rsplit(":", 1)[0]
                _copy_contained_file(resolved.suite_dir, hook_rel, tmp_dir)

            sha256 = compute_directory_sha256(tmp_dir)
            os.chmod(tmp_dir, 0o755)
            os.rename(tmp_dir, snapshot_dir)
        except BaseException:
            if tmp_dir.exists():
                shutil.rmtree(tmp_dir)
            raise

        provenance_payload = {
            "schema_version": "1",
            "experiment_id": experiment_id,
            "created_at": datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "suite": {
                "suite_id": resolved.suite.suite_id,
                "suite_schema_version": resolved.suite.schema_version,
                "git_commit": resolved.git_commit,
                "git_dirty": resolved.git_dirty,
                "sha256": sha256,
            },
            "runner": {
                "name": "agenttrial",
                "version": runner_version,
                "git_commit": runner_git_commit,
            },
        }
        provenance: ProvenanceSpec = self._registry.load("provenance", provenance_payload)

        # Write provenance.json last via temp file + atomic replace so missing file marks failure.
        prov_path = snapshot_dir / "provenance.json"
        fd, tmp_prov = tempfile.mkstemp(dir=snapshot_dir, prefix=".provenance.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(provenance_payload, indent=2) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp_prov, 0o644)
            os.replace(tmp_prov, prov_path)
        except OSError:
            if os.path.exists(tmp_prov):
                os.unlink(tmp_prov)
            raise

        return provenance

    def clone_snapshot(
        self,
        source_experiment_dir: Path,
        experiment_dir: Path,
        experiment_id: str,
        *,
        runner_version: str,
        runner_git_commit: str | None,
    ) -> ProvenanceSpec:
        """Clone a verified ``snapshot/`` from another experiment with preserved suite metadata."""
        source_prov = self.verify_snapshot(source_experiment_dir)
        source_snapshot_dir = source_experiment_dir / "snapshot"
        snapshot_dir = experiment_dir / "snapshot"
        tmp_dir = Path(tempfile.mkdtemp(dir=experiment_dir, prefix=".snapshot."))
        try:
            for item in sorted(source_snapshot_dir.iterdir()):
                if item.name == "provenance.json":
                    continue
                dest = tmp_dir / item.name
                if item.is_dir():
                    shutil.copytree(item, dest)
                else:
                    shutil.copy2(item, dest)
                    os.chmod(dest, 0o644)
            sha256 = compute_directory_sha256(tmp_dir)
            if sha256 != source_prov.suite.sha256:
                shutil.rmtree(tmp_dir)
            else:
                os.chmod(tmp_dir, 0o755)
                os.rename(tmp_dir, snapshot_dir)
        except BaseException:
            if tmp_dir.exists():
                shutil.rmtree(tmp_dir)
            raise

        if sha256 != source_prov.suite.sha256:
            msg = (
                f"Cloned snapshot SHA-256 mismatch for {experiment_id}: "
                f"expected {source_prov.suite.sha256}, got {sha256}"
            )
            raise SnapshotIntegrityError(msg)

        provenance_payload = {
            "schema_version": "1",
            "experiment_id": experiment_id,
            "created_at": datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "suite": {
                "suite_id": source_prov.suite.suite_id,
                "suite_schema_version": source_prov.suite.suite_schema_version,
                "git_commit": source_prov.suite.git_commit,
                "git_dirty": source_prov.suite.git_dirty,
                "sha256": sha256,
            },
            "runner": {
                "name": "agenttrial",
                "version": runner_version,
                "git_commit": runner_git_commit,
            },
        }
        provenance: ProvenanceSpec = self._registry.load("provenance", provenance_payload)

        prov_path = snapshot_dir / "provenance.json"
        fd, tmp_prov = tempfile.mkstemp(dir=snapshot_dir, prefix=".provenance.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(provenance_payload, indent=2) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp_prov, 0o644)
            os.replace(tmp_prov, prov_path)
        except OSError:
            if os.path.exists(tmp_prov):
                os.unlink(tmp_prov)
            raise

        return provenance

    def verify_snapshot(self, experiment_dir: Path) -> ProvenanceSpec:
        """Verify ``snapshot/`` completeness and SHA-256 integrity against ``provenance.json``."""
        snapshot_dir = experiment_dir / "snapshot"
        prov_path = snapshot_dir / "provenance.json"
        if not snapshot_dir.is_dir() or not prov_path.is_file():
            msg = f"Snapshot incomplete: missing provenance.json in {experiment_dir.name}"
            raise SnapshotIncompleteError(msg)
        provenance: ProvenanceSpec = self._registry.load_file("provenance", prov_path)
        actual_sha = compute_directory_sha256(snapshot_dir)
        if actual_sha != provenance.suite.sha256:
            msg = (
                f"Snapshot SHA-256 mismatch for {experiment_dir.name}: "
                f"expected {provenance.suite.sha256}, got {actual_sha}"
            )
            raise SnapshotIntegrityError(msg)
        return provenance
