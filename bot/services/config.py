from typing import Final

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.cache.config import CachedConfig, ConfigCache
from bot.errors import ExpectedError
from bot.models import ServerConfig
from bot.text import config as config_text

MAX_PREFIX_LENGTH: Final = 10


class ConfigService:
    def __init__(self, session: AsyncSession, cache: ConfigCache) -> None:
        self.session = session
        self.cache = cache

    async def get(self, server_id: str) -> CachedConfig:
        cached = await self.cache.get(server_id)
        if cached is not None:
            return cached

        query = select(
            ServerConfig.prefix,
            ServerConfig.suggestions_channel_id,
            ServerConfig.approved_channel_id,
            ServerConfig.rejected_channel_id,
        ).where(ServerConfig.server_id == server_id)
        async with self.session.begin():
            await self.lock(server_id)
            row = (await self.session.exec(query)).one_or_none()
            config = CachedConfig(*row) if row else CachedConfig()
            # Before unlocking, so it can't replace what save() has cleared
            await self.cache.set(server_id, config)

        return config

    async def set_prefix(self, server_id: str, prefix: str) -> None:
        # The prefix is shown inside backticks, so it can't contain one
        if (
            len(prefix) > MAX_PREFIX_LENGTH
            or not prefix.isprintable()
            or any(character.isspace() or character == "`" for character in prefix)
        ):
            raise ExpectedError(config_text.describe_invalid_prefix(MAX_PREFIX_LENGTH))

        await self.save(server_id, prefix=prefix)

    async def set_suggestions_channel(self, server_id: str, channel_id: str) -> None:
        await self.save(server_id, suggestions_channel_id=channel_id)

    async def set_approved_channel(self, server_id: str, channel_id: str | None) -> None:
        await self.save(server_id, approved_channel_id=channel_id)

    async def set_rejected_channel(self, server_id: str, channel_id: str | None) -> None:
        await self.save(server_id, rejected_channel_id=channel_id)

    async def save(self, server_id: str, **changes: str | None) -> None:
        # Two managers can set up a new server at once, so let Postgres pick
        statement = (
            insert(ServerConfig)
            .values(server_id=server_id, **changes)
            .on_conflict_do_update(
                index_elements=["server_id"], set_={**changes, "updated_at": func.now()}
            )
        )
        async with self.session.begin():
            await self.lock(server_id)
            await self.session.exec(statement)

        await self.cache.clear(server_id)

    async def lock(self, server_id: str) -> None:
        """Make other changes to this server's config wait until the transaction ends."""
        key = func.hashtextextended(server_id, 0)
        await self.session.exec(select(func.pg_advisory_xact_lock(key)))
