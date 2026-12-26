import logging
from typing import Final

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.models import Suggestion, SuggestionState
from bot.platform.errors import MissingError, PlatformError
from bot.platform.messages import Platform
from bot.telemetry import add_ids

log = logging.getLogger(__name__)

UP: Final = "👍"
DOWN: Final = "👎"
VOTE_EMOJI: Final = (UP, DOWN)
OPPOSITE: Final = {UP: DOWN, DOWN: UP}


class VoteService:
    def __init__(self, session: AsyncSession, platform: Platform) -> None:
        self.session = session
        self.platform = platform

    async def handle_vote(self, message_id: str, user_id: str, emoji: str) -> None:
        """Keep each person to one vote, and undo votes on finished suggestions."""
        query = select(Suggestion.sID, Suggestion.channel_id, Suggestion.state).where(
            Suggestion.message_id == message_id
        )
        async with self.session.begin():
            suggestion = (await self.session.exec(query)).one_or_none()

        if suggestion is None:
            return

        suggestion_id, channel_id, state = suggestion
        add_ids(suggestion_id=suggestion_id)
        unwanted = OPPOSITE[emoji] if state == SuggestionState.PENDING else emoji
        try:
            await self.platform.remove_vote(channel_id, message_id, user_id, unwanted)

        except MissingError:
            # Most people haven't voted the other way
            return

        except PlatformError as error:
            # At debug, as a missing permission would log this for every vote
            log.debug("Couldn't remove a vote on message %s: %s", message_id, error)
