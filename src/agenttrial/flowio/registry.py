"""The environments this installation provides, by type name (the composition root's choice)."""

from __future__ import annotations

from agenttrial.flow.environment import Registry
from agenttrial.flow.host import HostEnvironment
from agenttrial.flowio.container import ContainerEnvironment


def default_registry() -> Registry:
    return {"host": HostEnvironment(), "container": ContainerEnvironment()}
