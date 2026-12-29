"""The stub environment: stages are Python callables. They are the tests of the contracts.

The view a stub gets enforces the flow's lists mechanically (like a mount would), so a
stub that reads or writes outside its lists fails the same way a container stage would.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from agenttrial.flow.environment import Capabilities, Outcome, StageCall
from agenttrial.flow.errors import AccessDenied
from agenttrial.flow.model import EnvDef, StageDef
from agenttrial.flow.paths import clean_request, covered_by_any

logger = logging.getLogger(__name__)


class StubTimeout(Exception):
    """Raised by a stub to behave like a stage that ran out of time."""


class StubView:
    """What a stub stage can touch: its listed folders, its result folder, listed results."""

    def __init__(self, call: StageCall) -> None:
        self._call = call
        self.stage, self.unit, self.attempt = call.stage, call.unit, call.attempt
        self.env = dict(call.env)

    def _resolve(self, path: str, *, writing: bool) -> Path:
        cleaned = clean_request(path)
        allowed = self._call.write if writing else (*self._call.read, *self._call.write)
        if cleaned is None or not covered_by_any(cleaned, allowed):
            verb = "write" if writing else "read"
            why = f"stage '{self.stage}' may not {verb} '{path}'"
            raise AccessDenied(why)
        return self._call.workspace / cleaned

    def read(self, path: str) -> str:
        return self._resolve(path, writing=False).read_text(encoding="utf-8")

    def exists(self, path: str) -> bool:
        return self._resolve(path, writing=False).exists()

    def listdir(self, path: str) -> list[str]:
        return sorted(x.name for x in self._resolve(path, writing=False).iterdir())

    def write(self, path: str, text: str) -> None:
        target = self._resolve(path, writing=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def result_of(self, stage: str) -> dict[str, Any]:
        folder = self._call.results.get(stage)
        if folder is None:
            why = f"stage '{self.stage}' does not receive the result of '{stage}'"
            raise AccessDenied(why)
        return json.loads((folder / "result.json").read_text(encoding="utf-8"))

    def write_result_text(self, text: str) -> None:
        (self._call.result_dir / "result.json").write_text(text, encoding="utf-8")


Behavior = Callable[[StubView], "dict[str, Any] | None"]


class StubEnvironment:
    """Runs registered callables. A behavior returns the result dict (or writes its own text)."""

    type_name = "stub"

    def __init__(self, behaviors: Mapping[str, Behavior]) -> None:
        self.behaviors = dict(behaviors)
        self.calls: list[tuple[str, str, int]] = []

    def requirements(self, uses: Sequence[tuple[StageDef, EnvDef]]) -> list[str]:
        return [
            f"stage '{s.name}': no stub behavior is registered for it"
            for s, _ in uses
            if s.name not in self.behaviors
        ]

    def capabilities(self) -> Capabilities:
        return Capabilities(frozenset({"read", "write", "network"}))

    def run(self, call: StageCall) -> Outcome:
        self.calls.append((call.stage, call.unit, call.attempt))
        view = StubView(call)
        try:
            result = self.behaviors[call.stage](view)
        except StubTimeout:
            return Outcome("timeout", None, "stub timed out")
        except Exception as exc:
            logger.exception("stub stage '%s' crashed", call.stage)
            return Outcome("crashed", None, f"{type(exc).__name__}: {exc}")
        if result is not None:
            view.write_result_text(json.dumps(result))
        return Outcome("exited", 0, "")
