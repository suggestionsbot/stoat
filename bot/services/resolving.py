from sqlalchemy import func, update
from sqlmodel import col
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.errors import ExpectedError
from bot.models import Suggestion, SuggestionState
from bot.platform.errors import ForbiddenError, MissingError, PlatformError
from bot.platform.messages import Platform
from bot.services.authors import AuthorService
from bot.services.suggestions import SuggestionService, check_length, create_card
from bot.services.votes import VOTE_EMOJI
from bot.text import resolving as resolving_text
from bot.text.suggestions import MAX_REASON_BYTES


class ResolveService:
    """Approves and rejects suggestions.

    The bot can stop at any point. Until the result is published, only the claim is saved
    and the suggestion stays pending. After that, running it again tidies up.
    """

    def __init__(
        self,
        session: AsyncSession,
        platform: Platform,
        suggestions: SuggestionService,
        authors: AuthorService,
    ) -> None:
        self.session = session
        self.platform = platform
        self.suggestions = suggestions
        self.authors = authors

    async def resolve(
        self,
        suggestion: Suggestion,
        *,
        decision: SuggestionState,
        reason: str,
        staff_id: str,
        staff_name: str,
        result_channel_id: str | None,
    ) -> Suggestion:
        """Return the suggestion as it ended up, which may be an earlier decision."""
        reason = check_length(reason, MAX_REASON_BYTES, "reason")
        if suggestion.state == SuggestionState.DELETED:
            raise ExpectedError(resolving_text.DELETED)

        if suggestion.finished_at is not None:
            raise ExpectedError(resolving_text.describe_already(suggestion.state))

        if suggestion.state == SuggestionState.PENDING:
            suggestion = await self.suggestions.claim(suggestion)
            suggestion.state = decision
            suggestion.reason = reason or None
            suggestion.resolved_by_id = staff_id
            suggestion.resolved_by_name = staff_name
            await self.publish_or_release(suggestion, result_channel_id)

        await self.tidy_up(suggestion)
        if await self.finish(suggestion):
            await self.authors.tell_about_decision(suggestion)

        return suggestion

    async def publish_or_release(
        self, suggestion: Suggestion, result_channel_id: str | None
    ) -> None:
        try:
            await self.count_votes(suggestion)
            await self.publish(suggestion, result_channel_id)

        except CardDeleted:
            await self.suggestions.mark_as_deleted(suggestion)
            raise ExpectedError(resolving_text.DELETED) from None

        except PlatformError as error:
            await self.suggestions.save(suggestion, claimed_at=None)
            is_refused = isinstance(error, ForbiddenError | MissingError)
            message = resolving_text.REFUSED if is_refused else resolving_text.FAILED
            raise ExpectedError(message) from error

        await self.suggestions.save(
            suggestion,
            state=suggestion.state,
            reason=suggestion.reason,
            resolved_by_id=suggestion.resolved_by_id,
            resolved_by_name=suggestion.resolved_by_name,
            up_votes=suggestion.up_votes,
            down_votes=suggestion.down_votes,
            result_channel_id=suggestion.result_channel_id,
            result_message_id=suggestion.result_message_id,
        )

    async def count_votes(self, suggestion: Suggestion) -> None:
        if suggestion.message_id is None:
            # The bot stopped while posting the card
            raise CardDeleted

        try:
            votes = await self.platform.count_votes(
                suggestion.channel_id, suggestion.message_id, VOTE_EMOJI
            )

        except MissingError as error:
            raise CardDeleted from error

        suggestion.up_votes, suggestion.down_votes = votes

    async def publish(
        self, suggestion: Suggestion, result_channel_id: str | None
    ) -> None:
        card = create_card(suggestion)
        if result_channel_id is not None:
            message_id = await self.platform.post_card(result_channel_id, card)
            suggestion.result_channel_id = result_channel_id
            suggestion.result_message_id = message_id
            return

        try:
            await self.platform.edit_card(
                suggestion.channel_id, str(suggestion.message_id), card
            )

        except MissingError as error:
            raise CardDeleted from error

    async def tidy_up(self, suggestion: Suggestion) -> None:
        original = suggestion.channel_id, str(suggestion.message_id)
        try:
            if suggestion.result_message_id is not None:
                await self.platform.delete_card(*original)

            else:
                await self.platform.clear_votes(*original)

        except MissingError:
            # Someone else deleted it, or an earlier try did
            pass

        except PlatformError as error:
            message = resolving_text.describe_untidy(suggestion.state)
            raise ExpectedError(message) from error

    async def finish(self, suggestion: Suggestion) -> bool:
        """Return whether this is what finished it, so the author only gets one DM."""
        statement = (
            update(Suggestion)
            .where(
                col(Suggestion.id) == suggestion.id, col(Suggestion.finished_at).is_(None)
            )
            .values(finished_at=func.now())
            .returning(col(Suggestion.id))
        )
        async with self.session.begin():
            return (await self.session.exec(statement)).first() is not None


class CardDeleted(Exception):
    """The card is gone, so there is nothing left to resolve."""
