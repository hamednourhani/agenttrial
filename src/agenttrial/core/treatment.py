"""Treatment snapshot persistence and frozen ``--context`` loading.

Guarantees resume reads strictly from ``treatments/<arm>/treatment.json`` and
``treatments/<arm>/context/`` rather than live workspace files.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from agenttrial.contracts.types import (
    ContextBlock,
    ContextSkipped,
    TreatmentSpec,
)
from agenttrial.core.schemas import (
    CURRENT_TREATMENT_SCHEMA_VERSION,
    SchemaRegistry,
)


class InvalidContextError(ValueError):
    """Raised when a ``--context`` input is missing, binary, or non-UTF-8."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_utf8_bytes(path: Path) -> bytes:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        msg = f"Failed to read context file {path.name}: {exc}"
        raise InvalidContextError(msg) from exc
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        msg = f"Context file {path.name!r} is binary or not valid UTF-8"
        raise InvalidContextError(msg) from exc
    return raw


def treatment_paths(experiment_dir: Path, arm: str) -> tuple[Path, Path]:
    """Return ``(treatment_json_path, context_dir)`` under ``treatments/<arm>/``."""
    arm_dir = experiment_dir / "treatments" / arm
    return arm_dir / "treatment.json", arm_dir / "context"


def stub_script_snapshot_path(experiment_dir: Path, arm: str) -> Path:
    """Return the snapshotted stub script path under ``treatments/<arm>/``."""
    return experiment_dir / "treatments" / arm / "stub_script.json"


def copy_stub_script_snapshot(source_script: Path, experiment_dir: Path, arm: str) -> Path:
    """Copy a stub script into ``treatments/<arm>/stub_script.json`` with mode ``0644``."""
    dest = stub_script_snapshot_path(experiment_dir, arm)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source_script, dest)
    os.chmod(dest, 0o644)
    return dest


def validate_context_inputs(context_paths: Sequence[Path]) -> None:
    """Validate ``--context`` paths and UTF-8 readability before creating any files."""
    for input_path in context_paths:
        if not input_path.exists():
            msg = f"Context path does not exist: {input_path.name}"
            raise InvalidContextError(msg)
        if input_path.is_file():
            _read_utf8_bytes(input_path)
            continue
        if input_path.is_dir():
            for item in sorted(
                input_path.rglob("*"),
                key=lambda p: p.relative_to(input_path).as_posix(),
            ):
                rel_parts = item.relative_to(input_path).parts
                if any(part.startswith(".") for part in rel_parts):
                    continue
                if item.is_file():
                    _read_utf8_bytes(item)
            continue
        msg = f"Context path is neither a file nor directory: {input_path.name}"
        raise InvalidContextError(msg)


def snapshot_context_inputs(
    context_paths: Sequence[Path],
    experiment_dir: Path,
    arm: str,
) -> tuple[tuple[ContextBlock, ...], tuple[ContextSkipped, ...]]:
    """Copy repeatable ``--context`` inputs in exact CLI order into ``treatments/<arm>/context/``.

    Directories expand in sorted POSIX relative path order, skipping dot-directories
    and recording them in ``context_skipped``. Binary/non-UTF-8 files raise
    ``InvalidContextError``.
    """
    _, context_dir = treatment_paths(experiment_dir, arm)
    blocks: list[ContextBlock] = []
    skipped: list[ContextSkipped] = []
    order = 0

    for input_path in context_paths:
        if not input_path.exists():
            msg = f"Context path does not exist: {input_path.name}"
            raise InvalidContextError(msg)

        if input_path.is_file():
            raw = _read_utf8_bytes(input_path)
            order += 1
            rel_snapshot = f"treatments/{arm}/context/{order:03d}_{input_path.name}"
            dest = experiment_dir / rel_snapshot
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
            blocks.append(
                ContextBlock(
                    order=order,
                    label=input_path.name,
                    snapshot_path=rel_snapshot,
                    sha256=_sha256_bytes(raw),
                    bytes=len(raw),
                )
            )
            continue

        if input_path.is_dir():
            seen_skipped_dirs: set[str] = set()
            entries = sorted(
                input_path.rglob("*"),
                key=lambda p: p.relative_to(input_path).as_posix(),
            )
            for item in entries:
                rel = item.relative_to(input_path)
                rel_parts = rel.parts
                dot_index = next(
                    (idx for idx, part in enumerate(rel_parts) if part.startswith(".")),
                    None,
                )
                if dot_index is not None:
                    dot_rel = Path(*rel_parts[: dot_index + 1]).as_posix()
                    label = f"{input_path.name}/{dot_rel}"
                    if label not in seen_skipped_dirs:
                        seen_skipped_dirs.add(label)
                        skipped.append(ContextSkipped(label=label, reason="dot_dir"))
                    continue
                if not item.is_file():
                    continue
                raw = _read_utf8_bytes(item)
                order += 1
                rel_posix = rel.as_posix()
                label = f"{input_path.name}/{rel_posix}"
                rel_snapshot = f"treatments/{arm}/context/{order:03d}_{input_path.name}/{rel_posix}"
                dest = experiment_dir / rel_snapshot
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw)
                blocks.append(
                    ContextBlock(
                        order=order,
                        label=label,
                        snapshot_path=rel_snapshot,
                        sha256=_sha256_bytes(raw),
                        bytes=len(raw),
                    )
                )
            continue

        msg = f"Context path is neither a file nor directory: {input_path.name}"
        raise InvalidContextError(msg)

    if blocks:
        context_dir.mkdir(parents=True, exist_ok=True)
    return tuple(blocks), tuple(skipped)


def treatment_to_dict(spec: TreatmentSpec) -> dict[str, Any]:
    """Serialize a ``TreatmentSpec`` dataclass to a ``treatment/v4`` JSON object."""
    return {
        "schema_version": CURRENT_TREATMENT_SCHEMA_VERSION,
        "experiment_id": spec.experiment_id,
        "arm": spec.arm,
        "description": spec.description,
        "agent": spec.agent,
        "provider": spec.provider,
        "base_url": spec.base_url,
        "base_url_label": spec.base_url_label,
        "base_url_sha256": spec.base_url_sha256,
        "api_key_env": spec.api_key_env,
        "model": spec.model,
        "temperature": spec.temperature,
        "reasoning_effort": spec.reasoning_effort,
        "max_response_tokens": spec.max_response_tokens,
        "session_mode": spec.session_mode,
        "prompt_template_version": spec.prompt_template_version,
        "prompt_sha256": spec.prompt_sha256,
        "tool_set_version": spec.tool_set_version,
        "tool_schema_sha256": spec.tool_schema_sha256,
        "stub_script_sha256": spec.stub_script_sha256,
        "feedback_formatter_version": spec.feedback_formatter_version,
        "context": [
            {
                "order": block.order,
                "label": block.label,
                "snapshot_path": block.snapshot_path,
                "sha256": block.sha256,
                "bytes": block.bytes,
            }
            for block in spec.context
        ],
        "context_skipped": [
            {"label": item.label, "reason": item.reason}
            for item in spec.context_skipped
        ],
        "pricing": (
            None
            if spec.pricing is None
            else {
                "version": spec.pricing.version,
                "host": spec.pricing.host,
                "model": spec.pricing.model,
                "input_uncached_per_1m": spec.pricing.input_uncached_per_1m,
                "input_cached_per_1m": spec.pricing.input_cached_per_1m,
                "output_per_1m": spec.pricing.output_per_1m,
            }
        ),
        "metrics_collectors": list(spec.metrics_collectors),
        "forked_from": (
            None
            if spec.forked_from is None
            else {
                "arm": spec.forked_from.arm,
                "run_id": spec.forked_from.run_id,
                "task_id": spec.forked_from.task_id,
                "commit": spec.forked_from.commit,
                "inherited_task_ids": list(spec.forked_from.inherited_task_ids),
                "experiment_id": spec.forked_from.experiment_id,
            }
        ),
    }


def write_treatment(
    experiment_dir: Path,
    spec: TreatmentSpec,
    registry: SchemaRegistry,
) -> Path:
    """Validate and atomically persist ``treatments/<arm>/treatment.json``."""
    payload = treatment_to_dict(spec)
    registry.validate_raw("treatment", payload)
    treatment_path, _ = treatment_paths(experiment_dir, spec.arm)
    treatment_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=treatment_path.parent,
        prefix=".treatment.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, indent=2) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, treatment_path)
    except OSError:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return treatment_path


def load_treatment(
    experiment_dir: Path,
    arm: str,
    registry: SchemaRegistry,
) -> TreatmentSpec:
    """Load and validate ``treatments/<arm>/treatment.json`` into a ``TreatmentSpec``."""
    treatment_path, _ = treatment_paths(experiment_dir, arm)
    loaded: TreatmentSpec = registry.load_file("treatment", treatment_path)
    return loaded


def load_snapshotted_context_blocks(
    experiment_dir: Path,
    treatment: TreatmentSpec,
) -> tuple[tuple[str, str], ...]:
    """Read frozen context blocks strictly from ``treatments/<arm>/context/``."""
    blocks: list[tuple[str, str]] = []
    for entry in sorted(treatment.context, key=lambda b: b.order):
        path = experiment_dir / entry.snapshot_path
        content = path.read_text(encoding="utf-8")
        blocks.append((entry.label, content))
    return tuple(blocks)
