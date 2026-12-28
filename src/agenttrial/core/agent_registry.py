"""Agent adapter table with adapter-owned ``agent_config`` schemas (ADR-0011)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from jsonschema import Draft202012Validator

from agenttrial.contracts.protocols import Agent, AgentFactory
from agenttrial.contracts.types import TreatmentSpec
from agenttrial.core.adapter_errors import AdapterConfigError, UnknownAdapterError


@dataclass(frozen=True)
class _AgentEntry:
    factory: AgentFactory
    validator: Draft202012Validator | None
    config_version: str


class AgentTable:
    """Registered ``Agent`` factories with the JSON Schema and version of their config."""

    def __init__(self) -> None:
        self._entries: dict[str, _AgentEntry] = {}

    def register(
        self,
        name: str,
        factory: AgentFactory,
        config_schema: dict[str, Any] | None,
        config_version: str,
    ) -> None:
        validator = None
        if config_schema is not None:
            Draft202012Validator.check_schema(config_schema)
            validator = Draft202012Validator(config_schema)
        self._entries[name] = _AgentEntry(factory, validator, config_version)

    def names(self) -> list[str]:
        return sorted(self._entries)

    def config_version(self, name: str) -> str:
        return self._entry(name).config_version

    def validate(self, name: str, agent_config: Mapping[str, Any]) -> None:
        """Validate ``agent_config`` against the adapter's schema (any object if it has none)."""
        validator = self._entry(name).validator
        if validator is None:
            return
        errors = sorted(
            validator.iter_errors(dict(agent_config)), key=lambda err: list(err.absolute_path)
        )
        if errors:
            joined = "; ".join(
                f"{'.'.join(str(p) for p in err.absolute_path) or '$'}: {err.message}"
                for err in errors
            )
            msg = f"agent adapter {name!r} agent_config invalid: {joined}"
            raise AdapterConfigError(msg)

    def create(self, name: str, treatment: TreatmentSpec, api_key: str | None) -> Agent:
        return self._entry(name).factory(treatment, api_key)

    def _entry(self, name: str) -> _AgentEntry:
        entry = self._entries.get(name)
        if entry is None:
            msg = f"Unknown agent adapter: {name!r}"
            raise UnknownAdapterError(msg)
        return entry
