"""Structured stdlib logging setup with contextvars prefix and path scrubbing.

Console output goes strictly to ``stderr``; operator diagnostics always log at
DEBUG level to ``<experiment_dir>/.logs/<arm>/<run_id>.log``.
"""

from __future__ import annotations

import contextvars
import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from agenttrial.core.scrubber import PathScrubber, PathScrubbingFilter

_ctx_experiment_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "agenttrial_experiment_id",
    default="-",
)
_ctx_arm: contextvars.ContextVar[str] = contextvars.ContextVar("agenttrial_arm", default="-")
_ctx_run_id: contextvars.ContextVar[str] = contextvars.ContextVar("agenttrial_run_id", default="-")
_ctx_task_id: contextvars.ContextVar[str] = contextvars.ContextVar("agenttrial_task_id", default="")
_ctx_attempt: contextvars.ContextVar[int | None] = contextvars.ContextVar(
    "agenttrial_attempt",
    default=None,
)
_ctx_iteration: contextvars.ContextVar[int | None] = contextvars.ContextVar(
    "agenttrial_iteration",
    default=None,
)

_LEVEL_COLORS = {
    "DEBUG": "\033[2m",
    "INFO": "\033[36m",
    "WARNING": "\033[33m",
    "ERROR": "\033[31m",
    "CRITICAL": "\033[1;31m",
}
_RESET = "\033[0m"


def set_log_context(
    *,
    experiment_id: str | None = None,
    arm: str | None = None,
    run_id: str | None = None,
    task_id: str | None = None,
    attempt: int | None = None,
    iteration: int | None = None,
) -> None:
    """Update active logging context fields used on every console and file line."""
    if experiment_id is not None:
        _ctx_experiment_id.set(experiment_id)
    if arm is not None:
        _ctx_arm.set(arm)
    if run_id is not None:
        _ctx_run_id.set(run_id)
    if task_id is not None:
        _ctx_task_id.set(task_id)
    if attempt is not None:
        _ctx_attempt.set(attempt)
    if iteration is not None:
        _ctx_iteration.set(iteration)


def clear_log_context() -> None:
    """Reset logging context variables to defaults."""
    _ctx_experiment_id.set("-")
    _ctx_arm.set("-")
    _ctx_run_id.set("-")
    _ctx_task_id.set("")
    _ctx_attempt.set(None)
    _ctx_iteration.set(None)


def _format_context_prefix() -> str:
    parts = [
        _ctx_experiment_id.get(),
        f"{_ctx_arm.get()}/{_ctx_run_id.get()}",
    ]
    task_id = _ctx_task_id.get()
    if task_id:
        parts.append(task_id)
    attempt = _ctx_attempt.get()
    if attempt is not None:
        parts.append(f"a{attempt}")
    iteration = _ctx_iteration.get()
    if iteration is not None:
        parts.append(f"i{iteration}")
    return " ".join(parts)


class _AgentTrialFormatter(logging.Formatter):
    def __init__(self, *, use_color: bool) -> None:
        super().__init__(datefmt="%H:%M:%S")
        self._use_color = use_color

    def format(self, record: logging.LogRecord) -> str:
        timestamp = self.formatTime(record, self.datefmt)
        level = "WARN" if record.levelname == "WARNING" else record.levelname
        padded = f"{level:<5}"
        if self._use_color:
            color = _LEVEL_COLORS.get(record.levelname, "")
            level_text = f"{color}{padded}{_RESET}" if color else padded
        else:
            level_text = padded
        ctx = _format_context_prefix()
        line = f"{timestamp} {level_text} {ctx} {record.getMessage()}"
        if record.exc_text:
            line = f"{line}\n{record.exc_text}"
        if record.stack_info:
            line = f"{line}\n{record.stack_info}"
        return line


@dataclass
class RunLoggerHandle:
    """Handle owning attached handlers so tests and runs can cleanly detach them."""

    logger: logging.Logger
    log_path: Path
    console_handler: logging.Handler
    file_handler: logging.Handler

    def close(self) -> None:
        """Flush, close, and remove attached console and operator log handlers."""
        for handler in (self.console_handler, self.file_handler):
            handler.flush()
            self.logger.removeHandler(handler)
            handler.close()


def _should_use_color(stream: TextIO) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    isatty = getattr(stream, "isatty", None)
    return bool(isatty()) if callable(isatty) else False


def configure_logging(
    experiment_dir: Path,
    arm: str,
    run_id: str,
    scrubber: PathScrubber,
    *,
    console_level: int = logging.INFO,
    stream: TextIO | None = None,
    logger_name: str = "agenttrial",
) -> RunLoggerHandle:
    """Configure stderr console logging and always-DEBUG ``.logs/<arm>/<run_id>.log``.

    Installs ``PathScrubbingFilter`` on every attached handler.
    """
    log_path = experiment_dir / ".logs" / arm / f"{run_id}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(logger_name)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    target_stream = stream if stream is not None else sys.stderr
    scrub_filter = PathScrubbingFilter(scrubber)

    console_handler = logging.StreamHandler(target_stream)
    console_handler.setLevel(console_level)
    console_handler.setFormatter(_AgentTrialFormatter(use_color=_should_use_color(target_stream)))
    console_handler.addFilter(scrub_filter)

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(_AgentTrialFormatter(use_color=False))
    file_handler.addFilter(scrub_filter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    return RunLoggerHandle(
        logger=logger,
        log_path=log_path,
        console_handler=console_handler,
        file_handler=file_handler,
    )
