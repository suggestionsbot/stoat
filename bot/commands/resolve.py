import logging
from typing import Final

import linkd
import stoat
from stoat.ext import commands

from bot.commands.permissions import (
    RESULT_CHANNEL,
    Permission,
    check_channel,
    get_server,
    is_staff,
)
from bot.commands.replies import reply
from bot.errors import ExpectedError
from bot.models import SuggestionState
from bot.services.config import ConfigService
from bot.services.resolving import ResolveService
from bot.services.suggestions import SuggestionService
from bot.settings import Settings
from bot.text import links
from bot.text import resolving as resolving_text

log = logging.getLogger(__name__)

USAGE: Final = "<suggestion ID> [reason]"
PUBLISH: Final = RESULT_CHANNEL & ~Permission.BYPASS_SLOWMODE
TIDY_UP: Final = (
    Permission.VIEW_CHANNEL | Permission.READ_MESSAGE_HISTORY | Permission.MANAGE_MESSAGES
)


@commands.command(name="approve", usage=USAGE)
@commands.check(is_staff)
async def approve(context: commands.Context, *, text: str = "") -> None:
    await resolve(context, text, SuggestionState.APPROVED)


@commands.command(name="reject", usage=USAGE)
@commands.check(is_staff)
async def reject(context: commands.Context, *, text: str = "") -> None:
    await resolve(context, text, SuggestionState.REJECTED)


@linkd.inject
async def resolve(
    context: commands.Context,
    text: str,
    decision: SuggestionState,
    config: ConfigService = linkd.INJECTED,
    suggestions: SuggestionService = linkd.INJECTED,
    resolving: ResolveService = linkd.INJECTED,
    settings: Settings = linkd.INJECTED,
) -> None:
    server = get_server(context)
    suggestion, reason = await suggestions.find(server.id, text, context.message.replies)
    current = await config.get(server.id)
    result_channel_id = (
        current.approved_channel_id
        if decision == SuggestionState.APPROVED
        else current.rejected_channel_id
    )
    was_pending = suggestion.state == SuggestionState.PENDING
    if was_pending:
        check_channels(server, context.me, suggestion.channel_id, result_channel_id)

    staff = context.author
    name = staff.display_name or staff.name
    log.debug("%s (%s) chose %s for %s", name, staff.id, decision, suggestion.sID)
    resolved = await resolving.resolve(
        suggestion,
        decision=decision,
        reason=reason,
        staff_id=staff.id,
        staff_name=name,
        result_channel_id=result_channel_id,
    )
    link = links.create_message_link(
        settings.app_url,
        server.id,
        resolved.result_channel_id or resolved.channel_id,
        str(resolved.result_message_id or resolved.message_id),
    )
    describe = (
        resolving_text.describe_resolved
        if was_pending
        else resolving_text.describe_finished
    )
    await reply(
        context, resolving_text.SENT_TITLE, describe(resolved.sID, resolved.state, link)
    )


def check_channels(
    server: stoat.Server,
    me: stoat.Member | stoat.User,
    card_channel_id: str,
    result_channel_id: str | None,
) -> None:
    card_channel = server.get_channel(card_channel_id)
    if card_channel is not None:
        # If it is gone, resolving finds that out and marks the suggestion as deleted
        needed = TIDY_UP if result_channel_id else TIDY_UP | PUBLISH
        check_channel(server, card_channel, me, needed)

    if result_channel_id is not None:
        result_channel = server.get_channel(result_channel_id)
        if result_channel is None:
            raise ExpectedError(resolving_text.LOST_RESULT_CHANNEL)

        check_channel(server, result_channel, me, PUBLISH)
