"""Typed errors shared by the adapter registries."""

from __future__ import annotations


class UnknownAdapterError(ValueError):
    """Raised when a requested adapter name is not registered for a contract."""


class AdapterConfigError(ValueError):
    """Raised when an adapter config block fails its registered JSON Schema."""
