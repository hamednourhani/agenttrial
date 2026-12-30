"""Typed errors and the problem record used by compile and preflight."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Problem:
    """One thing wrong, with a stable code so every check can be tested by name."""

    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


class Problems:
    """Collects problems so a user sees all of them at once."""

    def __init__(self) -> None:
        self.items: list[Problem] = []

    def add(self, code: str, message: str) -> None:
        self.items.append(Problem(code, message))

    def __bool__(self) -> bool:
        return bool(self.items)


class FlowError(Exception):
    """Base class for every error this package raises on purpose."""


class _ProblemError(FlowError):
    def __init__(self, problems: list[Problem]) -> None:
        self.problems = list(problems)
        super().__init__("; ".join(str(p) for p in self.problems))


class CompileError(_ProblemError):
    """The suite, flow or arm is not valid. Raised before anything runs."""


class PreflightError(_ProblemError):
    """The machine cannot run this flow. Raised before any stage starts."""


class NotConfirmed(FlowError):
    """The person did not confirm the access plan."""


class FrozenMismatch(FlowError):
    """A resume was attempted with a flow whose frozen hash differs."""


class AccessDenied(FlowError):
    """A stage touched a path its flow entry does not list."""
