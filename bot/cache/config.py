from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class CachedConfig:
    """A server's choices. All are None if it hasn't set anything up."""

    prefix: str | None = None
    suggestions_channel_id: str | None = None
    approved_channel_id: str | None = None
    rejected_channel_id: str | None = None


class ConfigCache(Protocol):
    async def get(self, server_id: str) -> CachedConfig | None:
        """Return None if the server isn't cached."""
        ...

    async def set(self, server_id: str, config: CachedConfig) -> None: ...

    async def clear(self, server_id: str) -> None: ...


class MemoryConfigCache:
    def __init__(self) -> None:
        self.configs: dict[str, CachedConfig] = {}

    async def get(self, server_id: str) -> CachedConfig | None:
        return self.configs.get(server_id)

    async def set(self, server_id: str, config: CachedConfig) -> None:
        self.configs[server_id] = config

    async def clear(self, server_id: str) -> None:
        self.configs.pop(server_id, None)
