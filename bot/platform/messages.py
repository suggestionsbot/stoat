import asyncio
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Final

import aiohttp
import stoat

from bot.platform.errors import ForbiddenError, MissingError, PlatformError

REQUEST_ERRORS: Final = (stoat.HTTPException, aiohttp.ClientError, OSError)
REQUEST_TIMEOUT: Final = 30
"""stoat.py waits out rate limits, which could otherwise leave someone with no answer."""
NOT_FROM_STOAT: Final = ("", "Unknown", "RocketError")
"""What stoat.py calls an error page from a proxy, or an address Stoat doesn't have."""


@dataclass(frozen=True)
class Card:
    title: str
    description: str
    colour: str

    def to_embed(self) -> stoat.SendableEmbed:
        return stoat.SendableEmbed(
            title=self.title, description=self.description, color=self.colour
        )


class Platform:
    """Everything services ask Stoat to do. Failures raise a PlatformError."""

    def __init__(self, http: stoat.HTTPClient) -> None:
        self.http = http

    async def post_card(
        self, channel_id: str, card: Card, *, vote_emoji: Sequence[str] = ()
    ) -> str:
        """Return the ID of the new message. With vote_emoji, no others can be used."""
        votes = None
        if vote_emoji:
            votes = stoat.MessageInteractions(list(vote_emoji), restrict_reactions=True)

        async with translate_errors(REQUEST_TIMEOUT):
            message = await self.http.send_message(
                channel_id, embeds=[card.to_embed()], interactions=votes
            )

        return message.id

    async def edit_card(self, channel_id: str, message_id: str, card: Card) -> None:
        async with translate_errors(REQUEST_TIMEOUT):
            await self.http.edit_message(channel_id, message_id, embeds=[card.to_embed()])

    async def delete_card(self, channel_id: str, message_id: str) -> None:
        async with translate_errors(REQUEST_TIMEOUT):
            await self.http.delete_message(channel_id, message_id)

    async def send_dm(self, user_id: str, card: Card) -> None:
        async with translate_errors(REQUEST_TIMEOUT):
            channel = await self.http.open_dm(user_id)
            await self.http.send_message(channel.id, embeds=[card.to_embed()])

    async def is_channel_deleted(self, channel_id: str) -> bool:
        try:
            async with translate_errors(REQUEST_TIMEOUT):
                await self.http.get_channel(channel_id)

        except MissingError:
            return True

        except ForbiddenError:
            # It is still there, but the bot can't see it
            return False

        return False

    async def is_in_server(self, server_id: str) -> bool:
        try:
            async with translate_errors(REQUEST_TIMEOUT):
                await self.http.get_server(server_id)

        except MissingError:
            # Stoat also says this if the server exists but the bot isn't in it
            return False

        return True

    async def count_votes(
        self, channel_id: str, message_id: str, emoji: Sequence[str]
    ) -> list[int]:
        """Return the votes for each emoji, without the bot's own."""
        async with translate_errors(REQUEST_TIMEOUT):
            message = await self.http.get_message(channel_id, message_id)

        # The bot posted the card, so it is the author
        return [
            len(set(message.reactions.get(each, ())) - {message.author_id})
            for each in emoji
        ]

    async def clear_votes(self, channel_id: str, message_id: str) -> None:
        async with translate_errors(REQUEST_TIMEOUT):
            await self.http.clear_reactions(channel_id, message_id)

    async def remove_vote(
        self, channel_id: str, message_id: str, user_id: str, emoji: str
    ) -> None:
        # No timeout, as a busy suggestion can have many of these waiting
        async with translate_errors(timeout=None):
            await self.http.remove_reactions_from_message(
                channel_id, message_id, emoji, user=user_id
            )


@asynccontextmanager
async def translate_errors(timeout: float | None) -> AsyncGenerator[None]:  # noqa: ASYNC109
    try:
        async with asyncio.timeout(timeout):
            yield

    except stoat.NotFound as error:
        if error.type in NOT_FROM_STOAT:
            # Taking its word for it would mark suggestions as deleted for good
            raise PlatformError(repr(error)) from error

        raise MissingError(str(error)) from error

    except stoat.Forbidden as error:
        raise ForbiddenError(str(error)) from error

    except REQUEST_ERRORS as error:
        raise PlatformError(repr(error)) from error
