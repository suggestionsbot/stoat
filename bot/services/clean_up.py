import logging
from collections.abc import Sequence
from datetime import timedelta
from typing import Final

from sqlalchemy import (
    ARRAY,
    Delete,
    Text,
    Update,
    all_,
    any_,
    delete,
    func,
    literal,
    update,
)
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.cache.config import ConfigCache
from bot.models import ServerConfig, Suggestion
from bot.platform.errors import PlatformError
from bot.platform.messages import Platform

log = logging.getLogger(__name__)

RETENTION: Final = timedelta(days=30)
BATCH_SIZE: Final = 1000


class CleanUpService:
    """Tracks which servers removed the bot, and deletes data nobody needs any more."""

    def __init__(
        self, session: AsyncSession, platform: Platform, cache: ConfigCache
    ) -> None:
        self.session = session
        self.platform = platform
        self.cache = cache

    async def mark_as_removed(self, server_id: str) -> None:
        async with self.session.begin():
            await self.session.exec(
                update(ServerConfig)
                .where(
                    col(ServerConfig.server_id) == server_id,
                    col(ServerConfig.removed_at).is_(None),
                )
                .values(removed_at=func.now())
            )

    async def mark_as_returned(self, server_id: str) -> None:
        async with self.session.begin():
            await self.session.exec(
                update(ServerConfig)
                .where(
                    col(ServerConfig.server_id) == server_id,
                    col(ServerConfig.removed_at).is_not(None),
                )
                .values(removed_at=None)
            )

    async def compare_servers(self, server_ids: Sequence[str]) -> None:
        """Catch up on servers that added or removed the bot while it was offline."""
        # One array, as a query can only have 32,767 parameters
        current = literal(server_ids, ARRAY(Text))
        async with self.session.begin():
            await self.session.exec(
                update(ServerConfig)
                .where(
                    col(ServerConfig.server_id) == any_(current),
                    col(ServerConfig.removed_at).is_not(None),
                )
                .values(removed_at=None)
            )
            await self.session.exec(
                update(ServerConfig)
                .where(
                    col(ServerConfig.server_id) != all_(current),
                    col(ServerConfig.removed_at).is_(None),
                )
                .values(removed_at=func.now())
            )

    async def clean_up(self) -> None:
        wiped = await self.wipe_deleted_suggestions()
        servers = await self.delete_removed_servers()
        log.info(
            "Wiped %s deleted suggestions and the data of %s servers", wiped, servers
        )

    async def wipe_deleted_suggestions(self) -> int:
        batch = (
            select(Suggestion.id)
            .where(
                col(Suggestion.deleted_at) < func.now() - RETENTION,
                # Everyone has a name, so an empty one means it's already wiped
                Suggestion.author_name != "",
            )
            .limit(BATCH_SIZE)
        )
        return await self.run_in_batches(
            update(Suggestion)
            .where(col(Suggestion.id).in_(batch))
            .values(
                text="",
                note=None,
                reason=None,
                author_name="",
                note_by_name=None,
                resolved_by_name=None,
            )
        )

    async def delete_removed_servers(self) -> int:
        query = select(ServerConfig.server_id).where(
            col(ServerConfig.removed_at) < func.now() - RETENTION
        )
        async with self.session.begin():
            server_ids = (await self.session.exec(query)).all()

        deleted = 0
        for server_id in server_ids:
            try:
                is_member = await self.platform.is_in_server(server_id)

            except PlatformError as error:
                log.warning("Couldn't check if %s removed the bot: %s", server_id, error)
                continue

            if is_member:
                # Stoat's list of servers can miss some, or the bot missed an event
                await self.mark_as_returned(server_id)
                continue

            await self.delete_server(server_id)
            deleted += 1

        return deleted

    async def delete_server(self, server_id: str) -> None:
        batch = (
            select(Suggestion.id)
            .where(Suggestion.server_id == server_id)
            .limit(BATCH_SIZE)
        )
        await self.run_in_batches(delete(Suggestion).where(col(Suggestion.id).in_(batch)))
        # Last, so that a crash before this leaves it to be found again tomorrow
        async with self.session.begin():
            await self.session.exec(
                delete(ServerConfig).where(col(ServerConfig.server_id) == server_id)
            )

        await self.cache.clear(server_id)

    async def run_in_batches(self, statement: Update | Delete) -> int:
        """Run it until there is nothing left to change, and return how many were."""
        total = 0
        while True:
            async with self.session.begin():
                result = await self.session.exec(statement.returning(col(Suggestion.id)))
                changed = len(result.all())

            total += changed
            if changed < BATCH_SIZE:
                return total
