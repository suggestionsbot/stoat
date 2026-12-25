import asyncio
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from typing import Final

import aiohttp
import stoat

from bot.platform.errors import ForbiddenError, MissingError, PlatformError

REQUEST_ERRORS: Final = (stoat.HTTPException, aiohttp.ClientError, OSError)
POST_TIMEOUT: Final = 30
"""stoat.py waits out rate limits, which could otherwise leave someone with no answer."""


class Platform:
    """Everything services ask Stoat to do. Failures raise a PlatformError."""

    def __init__(self, http: stoat.HTTPClient) -> None:
        self.http = http

    async def post_card(
        self,
        channel_id: str,
        title: str,
        description: str,
        *,
        colour: str,
        vote_emoji: Sequence[str],
    ) -> str:
        """Return the ID of the new message. People can only react with vote_emoji."""
        embed = stoat.SendableEmbed(title=title, description=description, color=colour)
        votes = stoat.MessageInteractions(list(vote_emoji), restrict_reactions=True)
        async with translate_errors(), asyncio.timeout(POST_TIMEOUT):
            message = await self.http.send_message(
                channel_id, embeds=[embed], interactions=votes
            )

        return message.id

    async def remove_vote(
        self, channel_id: str, message_id: str, user_id: str, emoji: str
    ) -> None:
        async with translate_errors():
            await self.http.remove_reactions_from_message(
                channel_id, message_id, emoji, user=user_id
            )


@asynccontextmanager
async def translate_errors() -> AsyncGenerator[None]:
    try:
        yield

    except stoat.NotFound as error:
        raise MissingError(str(error)) from error

    except stoat.Forbidden as error:
        raise ForbiddenError(str(error)) from error

    except REQUEST_ERRORS as error:
        raise PlatformError(repr(error)) from error
