import asyncio
import logging
from collections.abc import Sequence
from typing import Final

from sqlalchemy import ColumnElement, update
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.models import Suggestion, SuggestionState
from bot.platform.errors import PlatformError
from bot.platform.messages import Platform
from bot.services.suggestions import DELETED, is_unclaimed
from bot.telemetry import stop_tracking

log = logging.getLogger(__name__)

CHANNEL_DELETE_DELAY: Final = 5
"""Stoat says a channel is deleted just before it deletes it."""


class DeletionService:
    """Marks pending suggestions as deleted when their card is."""

    def __init__(self, session: AsyncSession, platform: Platform) -> None:
        self.session = session
        self.platform = platform

    async def handle_messages(self, message_ids: Sequence[str]) -> None:
        await self.mark_as_deleted(col(Suggestion.message_id).in_(message_ids))

    async def handle_lost_channel(self, channel_id: str) -> None:
        """Stoat sends the same event when the bot can no longer see a channel."""
        is_here = col(Suggestion.channel_id) == channel_id
        is_pending = col(Suggestion.state) == SuggestionState.PENDING
        query = select(Suggestion.id).where(is_here, is_pending).limit(1)
        async with self.session.begin():
            if (await self.session.exec(query)).first() is None:
                stop_tracking()
                return

        await asyncio.sleep(CHANNEL_DELETE_DELAY)
        try:
            is_deleted = await self.platform.is_channel_deleted(channel_id)

        except PlatformError as error:
            log.warning("Couldn't check if channel %s is deleted: %s", channel_id, error)
            return

        if is_deleted:
            await self.mark_as_deleted(is_here)

    async def mark_as_deleted(self, where: ColumnElement[bool]) -> None:
        # The bot deletes cards itself, but only once they are resolved
        statement = (
            update(Suggestion)
            .where(where, is_unclaimed())
            .values(**DELETED)
            .returning(col(Suggestion.sID))
        )
        async with self.session.begin():
            deleted = (await self.session.exec(statement)).scalars().all()

        if not deleted:
            stop_tracking()
            return

        log.debug("Marked as deleted: %s", ", ".join(deleted))
