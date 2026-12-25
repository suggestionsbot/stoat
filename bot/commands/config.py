import re
from typing import Final

import linkd
import stoat
from stoat.ext import commands

from bot.commands.injection import inject
from bot.commands.permissions import Permission, find_missing, get_server, is_manager
from bot.commands.replies import reply
from bot.errors import ExpectedError
from bot.services.config import ConfigService
from bot.settings import Settings
from bot.text import config as config_text

CHANNEL_ID: Final = re.compile(r"<#(\w{26})>|(\w{26})")
RESULT_CHANNEL: Final = (
    Permission.VIEW_CHANNEL
    | Permission.SEND_MESSAGES
    | Permission.SEND_EMBEDS
    | Permission.BYPASS_SLOWMODE
)
SUGGESTIONS_CHANNEL: Final = (
    RESULT_CHANNEL
    | Permission.READ_MESSAGE_HISTORY
    | Permission.REACT
    | Permission.MANAGE_MESSAGES
)


@commands.group(
    name="config",
    usage=config_text.USAGE,
    invoke_without_command=True,
    case_insensitive=True,
    ignore_extra=False,
)
@commands.check(is_manager)
@inject
async def show_config(
    context: commands.Context,
    config: ConfigService = linkd.INJECTED,
    settings: Settings = linkd.INJECTED,
) -> None:
    current = await config.get(get_server(context).id)
    needed: dict[str, Permission] = {}
    for channel_id, permissions in (
        (current.suggestions_channel_id, SUGGESTIONS_CHANNEL),
        (current.approved_channel_id, RESULT_CHANNEL),
        (current.rejected_channel_id, RESULT_CHANNEL),
    ):
        if channel_id is not None:
            needed[channel_id] = needed.get(channel_id, Permission(0)) | permissions

    overview = config_text.describe_config(
        current.prefix or settings.default_prefix,
        current.suggestions_channel_id,
        current.approved_channel_id,
        current.rejected_channel_id,
    )
    problems = [
        describe_problems(context, channel_id, permissions)
        for channel_id, permissions in needed.items()
    ]
    await reply(context, config_text.TITLE, "".join([overview, *problems]))


@show_config.command(name="suggestions", usage="<channel>")
@commands.check(is_manager)
@inject
async def set_suggestions_channel(
    context: commands.Context, *, channel: str, config: ConfigService = linkd.INJECTED
) -> None:
    server = get_server(context)
    channel_id = find_channel(server, channel).id
    await config.set_suggestions_channel(server.id, channel_id)
    await reply(
        context,
        config_text.SAVED_TITLE,
        config_text.describe_suggestions_channel(channel_id)
        + describe_problems(context, channel_id, SUGGESTIONS_CHANNEL),
    )


@show_config.command(name="approved", usage="<channel or off>")
@commands.check(is_manager)
@inject
async def set_approved_channel(
    context: commands.Context, *, channel: str, config: ConfigService = linkd.INJECTED
) -> None:
    channel_id = read_result_channel(context, channel)
    await config.set_approved_channel(get_server(context).id, channel_id)
    await confirm_result_channel(context, "Approved", channel_id)


@show_config.command(name="rejected", usage="<channel or off>")
@commands.check(is_manager)
@inject
async def set_rejected_channel(
    context: commands.Context, *, channel: str, config: ConfigService = linkd.INJECTED
) -> None:
    channel_id = read_result_channel(context, channel)
    await config.set_rejected_channel(get_server(context).id, channel_id)
    await confirm_result_channel(context, "Rejected", channel_id)


@show_config.command(name="prefix")
@commands.check(is_manager)
@inject
async def set_prefix(
    context: commands.Context, *, prefix: str, config: ConfigService = linkd.INJECTED
) -> None:
    await config.set_prefix(get_server(context).id, prefix)
    await reply(context, config_text.SAVED_TITLE, config_text.describe_prefix(prefix))


def read_result_channel(context: commands.Context, text: str) -> str | None:
    if text.lower() == "off":
        return None

    return find_channel(get_server(context), text).id


async def confirm_result_channel(
    context: commands.Context, decision: str, channel_id: str | None
) -> None:
    description = config_text.describe_result_channel(decision, channel_id)
    if channel_id is not None:
        description += describe_problems(context, channel_id, RESULT_CHANNEL)

    await reply(context, config_text.SAVED_TITLE, description)


def find_channel(server: stoat.Server, text: str) -> stoat.TextChannel:
    """Find a channel by mention, ID or name.

    stoat.py's converter searches for names in every server the bot is in.
    """
    match = CHANNEL_ID.fullmatch(text)
    channel_id = match and (match[1] or match[2])
    name = text.removeprefix("#")
    found = [
        channel
        for channel in server.channels
        if isinstance(channel, stoat.TextChannel)
        and (channel.id == channel_id or channel.name == name)
    ]
    if not found:
        raise ExpectedError(config_text.CHANNEL_NOT_FOUND)

    if len(found) > 1:
        raise ExpectedError(config_text.SEVERAL_CHANNELS)

    return found[0]


def describe_problems(
    context: commands.Context, channel_id: str, needed: Permission
) -> str:
    server = get_server(context)
    channel = server.get_channel(channel_id)
    if channel is None:
        return config_text.describe_lost_channel(channel_id)

    missing = find_missing(server, channel, context.me, needed)
    names = [str(permission.name) for permission in missing]
    return config_text.describe_missing_permissions(channel_id, names) if names else ""
