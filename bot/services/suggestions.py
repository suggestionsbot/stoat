import math
from datetime import timedelta
from typing import Final

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.errors import ExpectedError
from bot.ids import generate_id
from bot.models import Suggestion
from bot.platform.errors import ForbiddenError, MissingError, PlatformError
from bot.platform.messages import Platform
from bot.services.votes import VOTE_EMOJI
from bot.text import suggestions as suggestion_text

COOLDOWN: Final = timedelta(seconds=60)
PENDING_COLOUR: Final = "#FFD663"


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
        # Postgres can't store null characters
        text = text.replace("\0", "").strip()
        size = len(suggestion_text.show_link_addresses(text).encode())
        if size > suggestion_text.MAX_SUGGESTION_BYTES:
            excess = size - suggestion_text.MAX_SUGGESTION_BYTES
            raise ExpectedError(suggestion_text.describe_too_long(excess))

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
            message_id = await self.post(suggestion)

        except PlatformError as error:
            async with self.session.begin():
                await self.session.delete(suggestion)

            raise ExpectedError(describe_failure(error)) from error

        async with self.session.begin():
            suggestion.message_id = message_id

        return suggestion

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

    async def post(self, suggestion: Suggestion) -> str:
        return await self.platform.post_card(
            suggestion.channel_id,
            suggestion_text.describe_card_title(suggestion.sID),
            suggestion_text.describe_card(
                author_id=suggestion.author_id,
                author_name=suggestion.author_name,
                state=suggestion.state,
                created_at=suggestion.created_at,
                text=suggestion.text,
            ),
            colour=PENDING_COLOUR,
            vote_emoji=VOTE_EMOJI,
        )


def describe_failure(error: PlatformError) -> str:
    if isinstance(error, MissingError):
        return suggestion_text.LOST_CHANNEL

    if isinstance(error, ForbiddenError):
        return suggestion_text.CANNOT_POST

    return suggestion_text.STOAT_FAILED
