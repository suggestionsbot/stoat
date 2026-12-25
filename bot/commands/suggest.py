import logging
from typing import Final

import linkd
from stoat.ext import commands

from bot.commands.injection import inject
from bot.commands.permissions import (
    SUGGESTIONS_CHANNEL,
    Permission,
    check_channel,
    get_server,
)
from bot.commands.replies import reply
from bot.errors import ExpectedError
from bot.services.config import ConfigService
from bot.services.suggestions import SuggestionService
from bot.settings import Settings
from bot.text import links
from bot.text import suggestions as suggestion_text

log = logging.getLogger(__name__)

NEEDED: Final = SUGGESTIONS_CHANNEL & ~Permission.BYPASS_SLOWMODE


@commands.command(name="suggest")
@inject
async def suggest(
    context: commands.Context,
    *,
    text: str,
    config: ConfigService = linkd.INJECTED,
    suggestions: SuggestionService = linkd.INJECTED,
    settings: Settings = linkd.INJECTED,
) -> None:
    server = get_server(context)
    channel_id = (await config.get(server.id)).suggestions_channel_id
    if channel_id is None:
        raise ExpectedError(suggestion_text.NO_CHANNEL)

    channel = server.get_channel(channel_id)
    if channel is None:
        raise ExpectedError(suggestion_text.LOST_CHANNEL)

    check_channel(server, channel, context.me, NEEDED)
    if context.message.attachments:
        raise ExpectedError(suggestion_text.NO_IMAGES)

    author = context.author
    name = author.display_name or author.name
    suggestion = await suggestions.submit(
        server_id=server.id,
        channel_id=channel_id,
        author_id=author.id,
        author_name=name,
        text=text,
    )
    log.debug("%s (%s) suggested %s in %s", name, author.id, suggestion.sID, server.id)
    if context.channel.id != channel_id:
        link = links.create_message_link(
            settings.app_url, server.id, channel_id, str(suggestion.message_id)
        )
        await reply(
            context,
            suggestion_text.SENT_TITLE,
            suggestion_text.describe_sent(channel_id, link),
        )
