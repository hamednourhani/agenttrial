"""The environments this installation provides, by type name (the composition root's choice)."""

from __future__ import annotations

from pathlib import Path

from agenttrial.flow.environment import Registry
from agenttrial.flow.host import HostEnvironment
from agenttrial.flowio.container import ContainerEnvironment


def default_registry(blueprint: Path | None = None) -> Registry:
    """`blueprint` is the frozen copy of the blueprint, for host stages that run its programs."""
    return {"host": HostEnvironment(blueprint), "container": ContainerEnvironment()}
