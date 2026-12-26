import asyncio
import logging
from typing import ClassVar, Final

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.models import Suggestion, SuggestionState
from bot.platform.errors import MissingError, PlatformError
from bot.platform.messages import Platform
from bot.telemetry import add_ids, stop_tracking

log = logging.getLogger(__name__)

UP: Final = "👍"
DOWN: Final = "👎"
VOTE_EMOJI: Final = (UP, DOWN)
OPPOSITE: Final = {UP: DOWN, DOWN: UP}


class VoteService:
    # Shared, as each vote gets its own service. Holds the message, user and emoji
    removals: ClassVar[dict[tuple[str, str, str], asyncio.Task[None] | None]] = {}

    def __init__(self, session: AsyncSession, platform: Platform) -> None:
        self.session = session
        self.platform = platform

    async def handle_vote(self, message_id: str, user_id: str, emoji: str) -> None:
        """Keep each person to one vote, and undo votes on finished suggestions."""
        query = select(
            Suggestion.sID,
            Suggestion.server_id,
            Suggestion.channel_id,
            Suggestion.state,
        ).where(Suggestion.message_id == message_id)
        async with self.session.begin():
            suggestion = (await self.session.exec(query)).one_or_none()

        if suggestion is None:
            stop_tracking()
            return

        suggestion_id, server_id, channel_id, state = suggestion
        add_ids(suggestion_id=suggestion_id, server_id=server_id)
        if state == SuggestionState.PENDING:
            add_ids(user_id=user_id, vote="up" if emoji == UP else "down")
            unwanted = OPPOSITE[emoji]

        else:
            # Too late to count, so it isn't recorded as a vote
            unwanted = emoji

        for each in (emoji, unwanted):
            earlier = self.removals.pop((message_id, user_id, each), None)
            if earlier is not None:
                # They voted again while it waited for a rate limit, so it could now
                # take away the new vote
                earlier.cancel()

        removal = (message_id, user_id, unwanted)
        self.removals[removal] = task = asyncio.current_task()
        try:
            await self.platform.remove_vote(channel_id, message_id, user_id, unwanted)

        except MissingError:
            # Most people haven't voted the other way
            return

        except PlatformError as error:
            # At debug, as a missing permission would log this for every vote
            log.debug("Couldn't remove a vote on message %s: %s", message_id, error)

        finally:
            if self.removals.get(removal) is task:
                del self.removals[removal]
