"""Real stoat.py servers and members to run commands against."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import stoat

from bot.commands.permissions import SUGGESTIONS_CHANNEL

SERVER = "S".ljust(26, "0")
IDEAS = "A".ljust(26, "0")
RESULTS = "B".ljust(26, "0")
MANAGE_SERVER = 1 << 1
ALL_NEEDED = SUGGESTIONS_CHANNEL
CACHE_CONTEXT = stoat.UndefinedCacheContext(type=stoat.CacheContextType.undefined)


def override(allow=0, deny=0):
    return {"a": int(allow), "d": int(deny)}


def create_role(rank, allow=0, deny=0):
    return {"name": "role", "rank": rank, "permissions": override(allow, deny)}


def create_channel(channel_id, name, **extra):
    return {
        "channel_type": "TextChannel",
        "_id": channel_id,
        "server": SERVER,
        "name": name,
        **extra,
    }


def add_server(bot, *, channels=None, roles=None, permissions=0, server_id=SERVER):
    channels = channels or [
        create_channel(IDEAS, "ideas"),
        create_channel(RESULTS, "results"),
    ]
    payload = {
        "_id": server_id,
        "owner": "OWNER",
        "name": "Test",
        "channels": [channel["_id"] for channel in channels],
        "default_permissions": int(permissions),
        "roles": roles
        or {
            "BOTS": create_role(2, allow=ALL_NEEDED),
            "MANAGERS": create_role(1, allow=MANAGE_SERVER),
        },
    }
    server = bot.state.parser.parse_server(payload, (False, channels))
    cache = bot.state.cache
    for channel in server.prepare_cached():
        cache.store_channel(channel, CACHE_CONTEXT)

    cache.store_server(server, CACHE_CONTEXT)
    add_member(bot, "BOT", ["BOTS"], server_id=server_id)
    return server


def add_member(bot, user_id, roles, *, server_id=SERVER, **extra):
    member = bot.state.parser.parse_member(
        {
            "_id": {"server": server_id, "user": user_id},
            "joined_at": "2026-01-01T00:00:00Z",
            "roles": roles,
            **extra,
        }
    )
    bot.state.cache.store_server_member(member, CACHE_CONTEXT)
    return member


async def run(
    bot,
    author,
    content,
    *,
    server=None,
    is_dm=False,
    channel_id="COMMANDS",
    images=(),
    replies=(),
):
    """Send a command and return the message, with its reply as message.reply."""
    server = server or bot.state.cache.get_server(SERVER, CACHE_CONTEXT)
    if is_dm:
        server = None

    channel = SimpleNamespace(
        id=channel_id,
        server=server,
        default_permissions=None,
        role_permissions={},
        send=AsyncMock(),
    )
    message = SimpleNamespace(
        id="MESSAGE",
        content=content,
        author_id=author.id,
        attachments=list(images),
        replies=list(replies),
        state=bot.state,
        webhook=None,
        get_author=lambda: author,
        get_server=lambda: (server, server.id if server else ""),
        channel=channel,
        delete=AsyncMock(),
        reply=None,
    )
    # In its own task, as the bot waits for the tasks that run commands
    await asyncio.create_task(
        bot.on_message_create(SimpleNamespace(message=message, shard=None))
    )
    while bot.command_tasks:
        await asyncio.wait(bot.command_tasks)

    if channel.send.await_count:
        message.reply = channel.send.await_args.kwargs["embeds"][0].description

    return message
