from enum import IntFlag
from typing import Final

import stoat
from stoat.ext import commands

from bot.errors import ExpectedError
from bot.text import errors as error_text


class Permission(IntFlag):
    """The permissions the bot uses. stoat.py doesn't have the last two yet."""

    VIEW_CHANNEL = 1 << 20
    READ_MESSAGE_HISTORY = 1 << 21
    SEND_MESSAGES = 1 << 22
    MANAGE_MESSAGES = 1 << 23
    SEND_EMBEDS = 1 << 26
    REACT = 1 << 29
    BYPASS_SLOWMODE = 1 << 39
    USE_EXTERNAL_EMOJIS = 1 << 41


ANSWER_COMMANDS: Final = Permission.VIEW_CHANNEL | Permission.SEND_MESSAGES
SOMETIMES_NEEDED: Final = Permission.BYPASS_SLOWMODE | Permission.USE_EXTERNAL_EMOJIS
"""Config lists these, but commands go ahead without them, as most still work."""
RESULT_CHANNEL: Final = (
    Permission.VIEW_CHANNEL
    | Permission.SEND_MESSAGES
    | Permission.SEND_EMBEDS
    | Permission.BYPASS_SLOWMODE
    | Permission.USE_EXTERNAL_EMOJIS
)
SUGGESTIONS_CHANNEL: Final = (
    RESULT_CHANNEL
    | Permission.READ_MESSAGE_HISTORY
    | Permission.REACT
    | Permission.MANAGE_MESSAGES
)


def get_server(context: commands.Context) -> stoat.Server:
    if context.server is None:
        raise ExpectedError(error_text.SERVER_ONLY)

    return context.server


async def check_bot_can_answer(context: commands.Context) -> bool:
    """Run before every command, so one that can't be answered changes nothing."""
    server = context.server
    if server is None:
        return True

    await load_missing_roles(context, server)
    if find_missing(server, context.channel, context.me, ANSWER_COMMANDS):  # ty: ignore[invalid-argument-type]
        # This reply should fail too, and gets logged when it does
        raise ExpectedError(error_text.CANNOT_ANSWER)

    return True


async def load_missing_roles(context: commands.Context, server: stoat.Server) -> None:
    """Add roles made since the bot connected, as stoat.py misses them."""
    role_ids: set[str] = set()
    for member in (context.author, context.me):
        role_ids.update(getattr(member, "role_ids", ()))

    if not role_ids <= server.roles.keys():
        fetched = await context.bot.fetch_server(server.id)
        server.roles.update(fetched.roles)


def is_manager(context: commands.Context) -> bool:
    if not get_server_permissions(context).manage_server:
        raise ExpectedError(error_text.MANAGERS_ONLY)

    return True


def is_staff(context: commands.Context) -> bool:
    if not get_server_permissions(context).manage_messages:
        raise ExpectedError(error_text.STAFF_ONLY)

    return True


def get_server_permissions(context: commands.Context) -> stoat.Permissions:
    # stoat.py keeps applying a timeout after it ends. Stoat already stops
    # people from sending commands during one
    return get_server(context).permissions_for(
        context.author, safe=False, include_timeout=False
    )


def check_channel(
    server: stoat.Server,
    channel: stoat.BaseServerChannel,
    me: stoat.Member | stoat.User,
    needed: Permission,
) -> None:
    missing = find_missing(server, channel, me, needed)
    if missing:
        names = [str(permission.name) for permission in missing]
        raise ExpectedError(error_text.describe_needed_permissions(channel.id, names))


def find_missing(
    server: stoat.Server,
    channel: stoat.BaseServerChannel,
    member: stoat.Member | stoat.User,
    needed: Permission,
) -> Permission:
    """Work out permissions in a channel in the same order as Stoat's backend.

    stoat.py's own version leaves out what roles allow across the whole server.
    """
    if member.id == server.owner_id:
        return Permission(0)

    roles = stoat.sort_member_roles(
        getattr(member, "role_ids", []), safe=False, server_roles=server.roles
    )
    overrides = [
        channel.default_permissions,
        *(role.permissions for role in roles),
        *(channel.role_permissions.get(role.id) for role in roles),
    ]
    held = server.default_permissions.value
    for override in overrides:
        if override is not None:
            held = (held | override.raw_allow) & ~override.raw_deny

    return needed & ~Permission(held)
