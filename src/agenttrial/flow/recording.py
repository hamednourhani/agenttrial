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

    def attempt_dir(self, unit: str, kind: str, stage: str, attempt: int) -> Path:
        return self.root / self.unit_dir(unit, kind) / stage / f"attempt-{attempt}"

    def fresh_result_dir(self, unit: str, kind: str, stage: str, attempt: int) -> Path:
        out = self.attempt_dir(unit, kind, stage, attempt) / "result"
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        return out

    def latest_result_dir(self, unit: str, kind: str, stage: str) -> Path | None:
        base = self.root / self.unit_dir(unit, kind) / stage
        found = (
            sorted(base.glob("attempt-*"), key=lambda p: int(p.name.split("-")[1]))
            if base.is_dir()
            else []
        )
        return found[-1] / "result" if found else None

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
