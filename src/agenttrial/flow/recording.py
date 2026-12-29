"""Where the runner keeps results and the verbatim record (read back only to resume)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from agenttrial.flow.scrub import Finding


class Recorder:
    def __init__(self, run_dir: Path) -> None:
        self.root = run_dir / "results"

    @staticmethod
    def unit_dir(unit: str, kind: str) -> str:
        return f"tasks/{unit}" if kind == "task" else unit

    def attempt_dir(self, unit: str, kind: str, stage: str, attempt: int, rnd: int = 0) -> Path:
        base = self.root / self.unit_dir(unit, kind) / stage
        return (base / f"round-{rnd}" if rnd else base) / f"attempt-{attempt}"

    def fresh_result_dir(
        self, unit: str, kind: str, stage: str, attempt: int, rnd: int = 0
    ) -> Path:
        out = self.attempt_dir(unit, kind, stage, attempt, rnd) / "result"
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        return out

    def latest_result_dir(self, unit: str, kind: str, stage: str) -> Path | None:
        """The newest attempt of the newest round, or None when the stage has not run."""
        base = self.root / self.unit_dir(unit, kind) / stage
        if not base.is_dir():
            return None
        found: list[tuple[int, int, Path]] = []
        for path in base.glob("attempt-*"):
            found.append((0, int(path.name.split("-")[1]), path))
        for path in base.glob("round-*/attempt-*"):
            found.append((int(path.parent.name.split("-")[1]), int(path.name.split("-")[1]), path))
        return max(found)[2] / "result" if found else None

    def archive_stalled(self, unit: str, kind: str) -> None:
        """A stalled task starts again: keep its old results aside, verbatim, never delete them."""
        old = self.root / self.unit_dir(unit, kind)
        if not old.is_dir():
            return
        n = 1
        while (self.root / "stalled" / f"{unit}-{n}").exists():
            n += 1
        (self.root / "stalled").mkdir(parents=True, exist_ok=True)
        old.rename(self.root / "stalled" / f"{unit}-{n}")

    def inherit(self, source_results: Path, units: tuple[str, ...]) -> None:
        """A fork keeps the finished units' results of the run it started from."""
        for unit in units:
            for rel in (f"tasks/{unit}", unit):
                src = source_results / rel
                if src.is_dir() and not (self.root / rel).exists():
                    shutil.copytree(src, self.root / rel, symlinks=True)

    def write_attempt(
        self, folder: Path, result: dict[str, Any], outcome: dict[str, Any], log: str
    ) -> None:
        (folder / "result.json").write_text(
            json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"
        )
        (folder.parent / "outcome.json").write_text(
            json.dumps(outcome, indent=2, sort_keys=True), encoding="utf-8"
        )
        (folder.parent / "log.txt").write_text(log, encoding="utf-8")

    def _append(self, name: str, row: dict[str, Any]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        with (self.root / name).open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, sort_keys=True) + "\n")

    def append_record(self, row: dict[str, Any]) -> None:
        self._append("record.jsonl", row)

    def append_findings(self, unit: str, stage: str, attempt: int, findings: list[Finding]) -> None:
        for f in findings:
            self._append(
                "findings.jsonl",
                {
                    "check": "RT_SCRUB",
                    "unit": unit,
                    "stage": stage,
                    "attempt": attempt,
                    **f.as_dict(),
                },
            )

    def read(self, name: str) -> list[dict[str, Any]]:
        path = self.root / name
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
