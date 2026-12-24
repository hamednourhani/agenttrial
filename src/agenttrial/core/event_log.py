"""Append-only, schema-validated, flock-protected JSONL event stream logger."""

from __future__ import annotations

import fcntl
import json
from pathlib import Path
from typing import Any

from agenttrial.core.models import RunLogEvent
from agenttrial.core.schemas import SchemaRegistry
from agenttrial.core.scrubber import PathScrubber


class EventLogger:
    """Append scrubbed, validated ``run-log/v1`` JSON lines under an exclusive ``flock``."""

    def __init__(
        self,
        log_path: Path,
        scrubber: PathScrubber,
        registry: SchemaRegistry | None = None,
    ) -> None:
        self.log_path = log_path
        self._scrubber = scrubber
        self._registry = registry if registry is not None else SchemaRegistry()

    def append(self, event: dict[str, Any]) -> None:
        """Scrub strings, validate against ``run-log``, and append one JSON line atomically."""
        scrubbed = self._scrubber.scrub_value(event)
        self._registry.validate_raw("run-log", scrubbed)
        line = json.dumps(scrubbed, separators=(",", ":"), ensure_ascii=False) + "\n"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as fh:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                fh.write(line)
                fh.flush()
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)

    def read_events(self) -> list[RunLogEvent]:
        """Read and upcast every JSONL event in ``self.log_path`` into typed dataclasses."""
        if not self.log_path.is_file():
            return []
        events: list[RunLogEvent] = []
        for raw_line in self.log_path.read_text(encoding="utf-8").splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue
            payload = json.loads(stripped)
            event: RunLogEvent = self._registry.load("run-log", payload)
            events.append(event)
        return events
