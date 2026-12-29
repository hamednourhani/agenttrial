"""FlowState (ADR-0019): explicit, atomic, separate from the logs.

The file is named state.yaml and holds JSON, which is valid YAML, so no YAML library is needed.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PENDING, RUNNING, PASS = "pending", "running", "pass"
FINAL = ("pass", "fail", "error", "skipped")


@dataclass
class StageProgress:
    attempts: int = 0
    status: str = PENDING
    runs: int = 0  # how many times the stage has started in this task; it survives a new try


@dataclass
class FlowState:
    name: str
    frozen_hash: str
    task: str
    tasks_done: list[str] = field(default_factory=list)
    position: str | None = None
    task_elapsed_seconds: float = 0.0
    stop_reason: str | None = None
    last_commit: str | None = None
    base_commit: str | None = None
    tries: dict[str, int] = field(default_factory=dict)  # loop id -> tries started
    stalled: bool = False
    stages: dict[str, StageProgress] = field(default_factory=dict)

    def to_doc(self) -> dict[str, Any]:
        spec: dict[str, Any] = {
            "frozen_hash": self.frozen_hash,
            "task": self.task,
            "tasks_done": list(self.tasks_done),
            "position": self.position,
            "task_elapsed_seconds": round(self.task_elapsed_seconds, 3),
            "stages": {
                n: {"attempts": s.attempts, "status": s.status, "runs": s.runs}
                for n, s in self.stages.items()
            },
        }
        if self.stop_reason:
            spec["stop_reason"] = self.stop_reason
        if self.last_commit:
            spec["last_commit"] = self.last_commit
        if self.base_commit:
            spec["base_commit"] = self.base_commit
        spec.update({"tries": dict(self.tries), "stalled": self.stalled})
        return {"kind": "FlowState", "version": "v1", "name": self.name, "spec": spec}

    @classmethod
    def from_doc(cls, doc: dict[str, Any]) -> FlowState:
        spec = doc["spec"]
        return cls(
            name=doc["name"],
            frozen_hash=spec["frozen_hash"],
            task=spec["task"],
            tasks_done=list(spec["tasks_done"]),
            position=spec.get("position"),
            task_elapsed_seconds=float(spec["task_elapsed_seconds"]),
            stop_reason=spec.get("stop_reason"),
            last_commit=spec.get("last_commit"),
            base_commit=spec.get("base_commit"),
            tries={k: int(v) for k, v in spec.get("tries", {}).items()},
            stalled=spec.get("stalled", False),
            stages={
                n: StageProgress(s["attempts"], s["status"], s.get("runs", 0))
                for n, s in spec["stages"].items()
            },
        )


class StateStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def exists(self) -> bool:
        return self.path.exists()

    def load(self) -> FlowState:
        return FlowState.from_doc(json.loads(self.path.read_text(encoding="utf-8")))

    def save(self, state: FlowState) -> None:
        """Temp file, then rename, so a crash never leaves a half-written state."""
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state.to_doc(), indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)
