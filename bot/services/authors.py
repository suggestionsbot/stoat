import logging

from bot.models import Suggestion
from bot.platform.errors import PlatformError
from bot.platform.messages import Card, Platform
from bot.services.suggestions import COLOURS
from bot.settings import Settings
from bot.text import dms as dm_text
from bot.text import links

log = logging.getLogger(__name__)


class AuthorService:
    """Tells people what happened to their suggestion. It never fails."""

    def __init__(self, platform: Platform, settings: Settings) -> None:
        self.platform = platform
        self.settings = settings

    async def tell_about_decision(self, suggestion: Suggestion) -> None:
        title = dm_text.describe_decision_title(suggestion.state)
        await self.send(suggestion, title, dm_text.describe_decision(suggestion))

    async def tell_about_note(self, suggestion: Suggestion) -> None:
        text = dm_text.describe_note(suggestion)
        await self.send(suggestion, dm_text.NOTE_TITLE, text)

    async def send(self, suggestion: Suggestion, title: str, text: str) -> None:
        link = links.create_card_link(self.settings.app_url, suggestion)
        description = dm_text.describe_dm(suggestion, text, link)
        card = Card(title, description, COLOURS[suggestion.state])
        try:
            await self.platform.send_dm(suggestion.author_id, card)

        except PlatformError as error:
            # They may have blocked the bot or left every server it is in
            log.info("Couldn't DM the author of %s: %s", suggestion.sID, error)
