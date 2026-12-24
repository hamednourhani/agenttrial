"""Explicit in-process AdapterRegistry with adapter-owned config schema validation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from jsonschema import Draft202012Validator

from agenttrial.contracts.protocols import (
    Agent,
    AgentFactory,
    Gate,
    GateFactory,
    Metrics,
    MetricsFactory,
    SmokeCheck,
    SmokeCheckFactory,
    Workspace,
    WorkspaceFactory,
)
from agenttrial.contracts.types import TreatmentSpec
from agenttrial.core.models import AdapterConfigBlock


class UnknownAdapterError(ValueError):
    """Raised when a requested adapter name is not registered for a contract."""


class AdapterConfigError(ValueError):
    """Raised when an adapter config block fails its registered JSON Schema."""


FactoryT = TypeVar("FactoryT")


@dataclass(frozen=True)
class _ConfigAdapterEntry(Generic[FactoryT]):
    factory: FactoryT
    validator: Draft202012Validator | None


def _validate_adapter_config(
    contract: str,
    block: AdapterConfigBlock,
    validator: Draft202012Validator | None,
) -> dict[str, Any]:
    payload = {"type": block.type, **dict(block.config)}
    if validator is None:
        return payload
    errors = sorted(validator.iter_errors(payload), key=lambda err: list(err.absolute_path))
    if errors:
        joined = "; ".join(
            f"{'.'.join(str(p) for p in err.absolute_path) or '$'}: {err.message}"
            for err in errors
        )
        msg = f"{contract} adapter {block.type!r} config invalid: {joined}"
        raise AdapterConfigError(msg)
    return payload


class AdapterRegistry:
    """Registry mapping adapter ``type`` names to typed factories and config schemas."""

    def __init__(self) -> None:
        self._workspaces: dict[str, WorkspaceFactory] = {}
        self._agents: dict[str, AgentFactory] = {}
        self._smoke_checks: dict[str, _ConfigAdapterEntry[SmokeCheckFactory]] = {}
        self._gates: dict[str, _ConfigAdapterEntry[GateFactory]] = {}
        self._metrics: dict[str, _ConfigAdapterEntry[MetricsFactory]] = {}

    def register_workspace(self, name: str, factory: WorkspaceFactory) -> None:
        """Register a ``Workspace`` adapter factory under ``name``."""
        self._workspaces[name] = factory

    def register_agent(self, name: str, factory: AgentFactory) -> None:
        """Register an ``Agent`` adapter factory under ``name``."""
        self._agents[name] = factory

    def register_smoke_check(
        self,
        name: str,
        factory: SmokeCheckFactory,
        config_schema: dict[str, Any] | None = None,
    ) -> None:
        """Register a ``SmokeCheck`` factory and optional JSON Schema for its config block."""
        validator = None
        if config_schema is not None:
            Draft202012Validator.check_schema(config_schema)
            validator = Draft202012Validator(config_schema)
        self._smoke_checks[name] = _ConfigAdapterEntry(factory=factory, validator=validator)

    def register_gate(
        self,
        name: str,
        factory: GateFactory,
        config_schema: dict[str, Any] | None = None,
    ) -> None:
        """Register a ``Gate`` factory and optional JSON Schema for its config block."""
        validator = None
        if config_schema is not None:
            Draft202012Validator.check_schema(config_schema)
            validator = Draft202012Validator(config_schema)
        self._gates[name] = _ConfigAdapterEntry(factory=factory, validator=validator)

    def register_metrics(
        self,
        name: str,
        factory: MetricsFactory,
        config_schema: dict[str, Any] | None = None,
    ) -> None:
        """Register a ``Metrics`` factory and optional JSON Schema for its config block."""
        validator = None
        if config_schema is not None:
            Draft202012Validator.check_schema(config_schema)
            validator = Draft202012Validator(config_schema)
        self._metrics[name] = _ConfigAdapterEntry(factory=factory, validator=validator)

    def create_workspace(self, name: str) -> Workspace:
        """Instantiate a registered ``Workspace`` adapter."""
        factory = self._workspaces.get(name)
        if factory is None:
            msg = f"Unknown workspace adapter: {name!r}"
            raise UnknownAdapterError(msg)
        return factory()

    def create_agent(
        self,
        name: str,
        treatment: TreatmentSpec,
        api_key: str | None = None,
    ) -> Agent:
        """Instantiate a registered ``Agent`` adapter."""
        factory = self._agents.get(name)
        if factory is None:
            msg = f"Unknown agent adapter: {name!r}"
            raise UnknownAdapterError(msg)
        return factory(treatment, api_key)

    def validate_block(
        self,
        kind: str,
        block: AdapterConfigBlock,
    ) -> dict[str, Any]:
        """Validate ``block`` against the registered schema for ``kind`` without instantiating."""
        tables = {
            "smoke_check": self._smoke_checks,
            "gate": self._gates,
            "metrics": self._metrics,
        }
        table = tables.get(kind)
        if table is None:
            msg = f"Unknown adapter kind: {kind!r}"
            raise UnknownAdapterError(msg)
        entry = table.get(block.type)
        if entry is None:
            msg = f"Unknown {kind} adapter: {block.type!r}"
            raise UnknownAdapterError(msg)
        return _validate_adapter_config(kind, block, entry.validator)

    def create_smoke_check(self, block: AdapterConfigBlock) -> SmokeCheck:
        """Validate ``block`` against its schema and instantiate the ``SmokeCheck`` adapter."""
        entry = self._smoke_checks.get(block.type)
        if entry is None:
            msg = f"Unknown smoke_check adapter: {block.type!r}"
            raise UnknownAdapterError(msg)
        validated = _validate_adapter_config("smoke_check", block, entry.validator)
        return entry.factory(validated)

    def create_gate(self, block: AdapterConfigBlock) -> Gate:
        """Validate ``block`` against its schema and instantiate the ``Gate`` adapter."""
        entry = self._gates.get(block.type)
        if entry is None:
            msg = f"Unknown gate adapter: {block.type!r}"
            raise UnknownAdapterError(msg)
        validated = _validate_adapter_config("gate", block, entry.validator)
        return entry.factory(validated)

    def create_metrics(self, block: AdapterConfigBlock) -> Metrics:
        """Validate ``block`` against its schema and instantiate the ``Metrics`` adapter."""
        entry = self._metrics.get(block.type)
        if entry is None:
            msg = f"Unknown metrics adapter: {block.type!r}"
            raise UnknownAdapterError(msg)
        validated = _validate_adapter_config("metrics", block, entry.validator)
        return entry.factory(validated)

    def list_adapters(self) -> dict[str, list[str]]:
        """Return registered adapter names sorted per contract."""
        return {
            "workspace": sorted(self._workspaces.keys()),
            "agent": sorted(self._agents.keys()),
            "smoke_check": sorted(self._smoke_checks.keys()),
            "gate": sorted(self._gates.keys()),
            "metrics": sorted(self._metrics.keys()),
        }
