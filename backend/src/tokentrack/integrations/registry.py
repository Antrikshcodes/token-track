"""Registry for TokenTrack cloud provider adapters."""
from __future__ import annotations

from tokentrack.integrations.base import ProviderAdapter


class ProviderRegistry:
    """In-memory registry mapping normalized provider IDs to their adapters."""

    def __init__(self) -> None:
        self._adapters: dict[str, ProviderAdapter] = {}

    def register(self, adapter: ProviderAdapter) -> None:
        self._adapters[adapter.provider_id.casefold()] = adapter

    def get(self, provider_id: str) -> ProviderAdapter:
        key = provider_id.casefold().strip()
        if key not in self._adapters:
            raise KeyError(f"Unsupported provider '{provider_id}'.")
        return self._adapters[key]

    def list_ids(self) -> list[str]:
        return list(self._adapters.keys())

    def all(self) -> list[ProviderAdapter]:
        return list(self._adapters.values())
