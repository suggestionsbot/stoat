import logging
from typing import Final

import linkd
import stoat
from stoat.ext import commands

from bot.commands.injection import inject
from bot.commands.permissions import Permission, check_channel, get_server, is_staff
from bot.commands.replies import reply
from bot.models import Suggestion
from bot.services.notes import NoteService
from bot.services.suggestions import SuggestionService
from bot.settings import Settings
from bot.text import links
from bot.text import notes as note_text

log = logging.getLogger(__name__)

EDIT_CARD: Final = (
    Permission.VIEW_CHANNEL
    | Permission.READ_MESSAGE_HISTORY
    | Permission.SEND_MESSAGES
    | Permission.SEND_EMBEDS
)


@commands.command(name="note", usage="<suggestion ID> <text>")
@commands.check(is_staff)
@inject
async def note(
    context: commands.Context,
    *,
    text: str = "",
    suggestions: SuggestionService = linkd.INJECTED,
    notes: NoteService = linkd.INJECTED,
    settings: Settings = linkd.INJECTED,
) -> None:
    server = get_server(context)
    suggestion, words = await suggestions.find(server.id, text, context.message.replies)
    check_card_channel(server, context.me, suggestion)
    staff = context.author
    name = staff.display_name or staff.name
    log.debug("%s (%s) set the note on %s", name, staff.id, suggestion.sID)
    await notes.set_note(suggestion, words, staff_id=staff.id, staff_name=name)
    await confirm(context, suggestion, settings)


@commands.command(name="removenote", usage="<suggestion ID>")
@commands.check(is_staff)
@inject
async def remove_note(
    context: commands.Context,
    *,
    text: str = "",
    suggestions: SuggestionService = linkd.INJECTED,
    notes: NoteService = linkd.INJECTED,
    settings: Settings = linkd.INJECTED,
) -> None:
    server = get_server(context)
    suggestion, _ = await suggestions.find(server.id, text, context.message.replies)
    check_card_channel(server, context.me, suggestion)
    staff = context.author
    name = staff.display_name or staff.name
    log.debug("%s (%s) removed the note on %s", name, staff.id, suggestion.sID)
    await notes.remove_note(suggestion)
    await confirm(context, suggestion, settings)


async def confirm(
    context: commands.Context, suggestion: Suggestion, settings: Settings
) -> None:
    link = links.create_card_link(settings.app_url, suggestion)
    await reply(context, note_text.SAVED_TITLE, note_text.describe_saved(link))


def check_card_channel(
    server: stoat.Server, me: stoat.Member | stoat.User, suggestion: Suggestion
) -> None:
    channel = server.get_channel(suggestion.result_channel_id or suggestion.channel_id)
    if channel is not None:
        # If it is gone, updating the card finds that out
        check_channel(server, channel, me, EDIT_CARD)
