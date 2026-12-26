import math
from collections.abc import Sequence
from datetime import timedelta
from typing import Final

from sqlalchemy import func, or_
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.errors import ExpectedError
from bot.ids import generate_id
from bot.models import Suggestion, SuggestionState
from bot.platform.errors import ForbiddenError, MissingError, PlatformError
from bot.platform.messages import Card, Platform
from bot.services.votes import VOTE_EMOJI
from bot.text import resolving as resolving_text
from bot.text import suggestions as suggestion_text

COOLDOWN: Final = timedelta(seconds=60)
COLOURS: Final[dict[str, str]] = {
    SuggestionState.PENDING: "#FFD663",
    SuggestionState.APPROVED: "#00E640",
    SuggestionState.REJECTED: "#CF000F",
}


class SuggestionService:
    def __init__(self, session: AsyncSession, platform: Platform) -> None:
        self.session = session
        self.platform = platform

    async def submit(
        self,
        *,
        server_id: str,
        channel_id: str,
        author_id: str,
        author_name: str,
        text: str,
    ) -> Suggestion:
        text = check_length(text, suggestion_text.MAX_SUGGESTION_BYTES, "suggestion")
        async with self.session.begin():
            await self.check_cooldown(server_id, author_id)
            suggestion = await self.create(
                server_id=server_id,
                channel_id=channel_id,
                author_id=author_id,
                author_name=author_name,
                text=text,
            )

        try:
            message_id = await self.platform.post_card(
                channel_id, create_card(suggestion), vote_emoji=VOTE_EMOJI
            )

        except PlatformError as error:
            async with self.session.begin():
                await self.session.delete(suggestion)

            raise ExpectedError(describe_failure(error)) from error

        async with self.session.begin():
            suggestion.message_id = message_id

        return suggestion

    async def find(
        self, server_id: str, text: str, replied_to: Sequence[str]
    ) -> tuple[Suggestion, str]:
        """Find what a staff command is about, from its first word or a reply to a card.

        Returns the suggestion and the rest of the text, such as the reason.
        """
        first_word, rest = ([*text.split(maxsplit=1), "", ""])[:2]
        suggestion_id = first_word.lower()
        query = select(Suggestion).where(
            Suggestion.server_id == server_id,
            or_(
                col(Suggestion.sID) == suggestion_id,
                col(Suggestion.message_id).in_(replied_to),
                col(Suggestion.result_message_id).in_(replied_to),
            ),
        )
        async with self.session.begin():
            found = (await self.session.exec(query)).all()

        if not found:
            raise ExpectedError(resolving_text.NOT_FOUND)

        if len(found) > 1:
            is_named = any(each.sID == suggestion_id for each in found)
            raise ExpectedError(
                resolving_text.DIFFERENT_CARD
                if is_named
                else resolving_text.SEVERAL_CARDS
            )

        # Ordinary words such as "long-term" look like an ID too, so compare them
        return found[0], rest if found[0].sID == suggestion_id else text

    async def check_cooldown(self, server_id: str, author_id: str) -> None:
        # Makes a second suggestion sent at the same moment wait for the first
        lock = func.hashtextextended(f"{server_id}:{author_id}", 0)
        await self.session.exec(select(func.pg_advisory_xact_lock(lock)))

        age = func.clock_timestamp() - col(Suggestion.created_at)
        query = select(func.min(age)).where(
            Suggestion.server_id == server_id,
            Suggestion.author_id == author_id,
            age < COOLDOWN,
        )
        latest = (await self.session.exec(query)).one()
        if latest is not None:
            seconds = math.ceil((COOLDOWN - latest).total_seconds())
            raise ExpectedError(suggestion_text.describe_cooldown(seconds))

    async def create(self, **values: str) -> Suggestion:
        while True:
            statement = (
                insert(Suggestion)
                .values(sID=generate_id(), **values)
                .on_conflict_do_nothing(index_elements=["sID"])
                .returning(Suggestion)
            )
            suggestion = (await self.session.exec(statement)).scalar_one_or_none()
            if suggestion is not None:
                return suggestion


def create_card(suggestion: Suggestion) -> Card:
    return Card(
        title=suggestion_text.describe_card_title(suggestion.sID),
        description=suggestion_text.describe_card(suggestion),
        colour=COLOURS[suggestion.state],
    )


def check_length(text: str, limit: int, what: str) -> str:
    """Return the text ready to save, or refuse it if it won't fit on the card."""
    # Postgres can't store null characters
    text = text.replace("\0", "").strip()
    excess = len(suggestion_text.show_link_addresses(text).encode()) - limit
    if excess > 0:
        raise ExpectedError(suggestion_text.describe_too_long(what, excess))

    return text


def describe_failure(error: PlatformError) -> str:
    if isinstance(error, MissingError):
        return suggestion_text.LOST_CHANNEL

    if isinstance(error, ForbiddenError):
        return suggestion_text.CANNOT_POST

    return suggestion_text.STOAT_FAILED
