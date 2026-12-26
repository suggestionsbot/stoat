from sqlalchemy import func
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.errors import ExpectedError
from bot.models import Suggestion, SuggestionState
from bot.platform.errors import MissingError, PlatformError
from bot.platform.messages import Platform
from bot.services.authors import AuthorService
from bot.services.suggestions import SuggestionService, check_length, create_card
from bot.text import notes as note_text
from bot.text import resolving as resolving_text
from bot.text.suggestions import MAX_NOTE_BYTES


class NoteService:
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

    async def set_note(
        self, suggestion: Suggestion, note: str, *, staff_id: str, staff_name: str
    ) -> None:
        note = check_length(note, MAX_NOTE_BYTES, "note")
        if not note:
            raise ExpectedError(note_text.NO_TEXT)

        await self.change(suggestion, note, staff_id, staff_name)

    async def remove_note(self, suggestion: Suggestion) -> None:
        await self.change(suggestion, None, None, None)

    async def change(
        self,
        suggestion: Suggestion,
        note: str | None,
        staff_id: str | None,
        staff_name: str | None,
    ) -> None:
        if suggestion.state == SuggestionState.DELETED:
            raise ExpectedError(resolving_text.DELETED)

        is_pending = suggestion.state == SuggestionState.PENDING
        if is_pending:
            # Otherwise this could put a pending card over a result
            suggestion = await self.suggestions.claim(suggestion)

        is_changed = suggestion.note != note
        if is_changed:
            suggestion = await self.suggestions.save(
                suggestion,
                note=note,
                note_by_id=staff_id,
                note_by_name=staff_name,
                note_at=None if note is None else func.now(),
            )

        # Even if nothing changed, as the card may not have been updated last time
        is_updated = await self.update_card(suggestion)
        if is_pending:
            await self.suggestions.save(suggestion, claimed_at=None)

        if is_changed:
            await self.authors.tell_about_note(suggestion)

        if not is_updated:
            raise ExpectedError(note_text.CARD_NOT_UPDATED)

    async def update_card(self, suggestion: Suggestion) -> bool:
        channel_id = suggestion.result_channel_id or suggestion.channel_id
        message_id = suggestion.result_message_id or suggestion.message_id
        if message_id is None:
            # The bot stopped while posting the card
            return await self.handle_missing_card(suggestion)

        try:
            await self.platform.edit_card(channel_id, message_id, create_card(suggestion))

        except MissingError:
            return await self.handle_missing_card(suggestion)

        except PlatformError:
            return False

        return True

    async def handle_missing_card(self, suggestion: Suggestion) -> bool:
        if suggestion.state == SuggestionState.PENDING:
            await self.suggestions.mark_as_deleted(suggestion)
            raise ExpectedError(resolving_text.DELETED)

        return False
