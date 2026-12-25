import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, PropertyMock

import pytest
import stoat
from linkd import Contexts
from sqlmodel import select

from bot.cache.config import CachedConfig, MemoryConfigCache
from bot.client import SuggestionsBot
from bot.commands import config as config_commands
from bot.commands.permissions import Permission, find_missing
from bot.container import create_manager
from bot.database import create_session, run_migrations
from bot.models import ServerConfig
from bot.services.config import ConfigService
from bot.text import config as config_text
from bot.text import errors as error_text

SERVER = "S".ljust(26, "0")
IDEAS = "A".ljust(26, "0")
RESULTS = "B".ljust(26, "0")
MANAGE_SERVER = 1 << 1
ALL_NEEDED = config_commands.SUGGESTIONS_CHANNEL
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


@pytest.fixture
async def bot(settings, monkeypatch):
    me = PropertyMock(return_value=SimpleNamespace(id="BOT"))
    monkeypatch.setattr(SuggestionsBot, "me", me)
    # Members only have a name and bot flag when their user is cached too
    monkeypatch.setattr(stoat.Member, "name", "sam")
    monkeypatch.setattr(stoat.Member, "display_name", "Sam")
    monkeypatch.setattr(stoat.Member, "bot", None)
    manager = create_manager(settings)
    async with manager.enter_context(Contexts.ROOT) as root:
        bot = await root.get(SuggestionsBot)
        await run_migrations(bot.engine)
        yield bot

    await manager.close()


@pytest.fixture
def server(bot):
    return add_server(bot)


@pytest.fixture
def manager(bot, server):
    return add_member(bot, "MANAGER", ["MANAGERS"])


async def run(bot, author, content, *, server=None, is_dm=False):
    """Send a command and return the message, with its reply as message.reply."""
    server = server or bot.state.cache.get_server(SERVER, CACHE_CONTEXT)
    if is_dm:
        server = None

    channel = SimpleNamespace(
        id="COMMANDS",
        server=server,
        default_permissions=None,
        role_permissions={},
        send=AsyncMock(),
    )
    message = SimpleNamespace(
        content=content,
        author_id=author.id,
        attachments=[],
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


async def get_rows(bot):
    async with create_session(bot.engine) as session:
        return (await session.exec(select(ServerConfig))).all()


async def test_a_manager_can_set_the_bot_up(bot, manager):
    message = await run(bot, manager, f"s!config suggestions <#{IDEAS}>")
    message.delete.assert_awaited_once()
    assert message.reply == config_text.describe_suggestions_channel(IDEAS)

    await run(bot, manager, "s!Config APPROVED #results")
    await run(bot, manager, f"s!config rejected {RESULTS}")
    overview = (await run(bot, manager, "s!config")).reply

    assert overview == config_text.describe_config("s!", IDEAS, RESULTS, RESULTS)
    (row,) = await get_rows(bot)
    assert (row.server_id, row.suggestions_channel_id) == (SERVER, IDEAS)

    await run(bot, manager, "s!config approved off")
    (row,) = await get_rows(bot)
    assert (row.approved_channel_id, row.rejected_channel_id) == (None, RESULTS)


@pytest.mark.parametrize(
    "command",
    [
        "config",
        f"config suggestions {IDEAS}",
        f"config approved {IDEAS}",
        "config rejected off",
        "config prefix !",
    ],
)
async def test_nobody_else_can(bot, server, command):
    member = add_member(bot, "MEMBER", [])

    message = await run(bot, member, f"s!{command}")

    assert message.reply == error_text.MANAGERS_ONLY
    message.delete.assert_not_awaited()
    assert await get_rows(bot) == []


async def test_managing_one_channel_is_not_enough(bot, server):
    member = add_member(bot, "MEMBER", ["CHANNEL MANAGERS"])
    server.roles["CHANNEL MANAGERS"] = server.roles["BOTS"]
    for channel in server.channels:
        channel.role_permissions["CHANNEL MANAGERS"] = stoat.PermissionOverride(
            allow=stoat.Permissions.all()
        )

    assert (await run(bot, member, "s!config")).reply == error_text.MANAGERS_ONLY


async def test_the_owner_needs_no_roles(bot, server):
    owner = add_member(bot, "OWNER", [])

    assert "**Prefix:**" in (await run(bot, owner, "s!config")).reply


async def test_a_manager_can_use_it_after_a_timeout_ends(bot, manager):
    manager.timed_out_until = datetime.now(UTC) - timedelta(hours=1)

    assert "**Prefix:**" in (await run(bot, manager, "s!config")).reply


async def test_config_does_not_work_in_dms(bot, manager):
    message = await run(bot, manager, "s!config", is_dm=True)

    assert message.reply == error_text.SERVER_ONLY


async def test_the_prefix_changes_for_one_server(bot, manager):
    reply = (await run(bot, manager, "s!config prefix ?")).reply
    assert reply == config_text.describe_prefix("?")

    assert (await run(bot, manager, "s!config")).reply is None
    assert "**Prefix:** `?`" in (await run(bot, manager, "?config")).reply
    assert "`?help`" in (await run(bot, manager, "?help")).reply
    assert "**Prefix:** `?`" in (await run(bot, manager, "<@BOT> config")).reply

    other = add_server(bot, server_id="T".ljust(26, "0"))
    assert "`s!help`" in (await run(bot, manager, "s!help", server=other)).reply


@pytest.mark.parametrize("prefix", ["a b", "`", "x" * 11, "a\u200bb"])
async def test_unusable_prefixes_are_refused(bot, manager, prefix):
    message = await run(bot, manager, f"s!config prefix {prefix}")

    assert message.reply == config_text.describe_invalid_prefix(10)
    assert await get_rows(bot) == []


@pytest.mark.parametrize(
    ("content", "usage"),
    [
        ("s!config sugestions #ideas", f"`config {config_text.USAGE}`"),
        ("s!config suggestions", "`config suggestions <channel>`"),
        ("s!config prefix", "`config prefix <prefix>`"),
    ],
)
async def test_mistakes_show_how_to_use_the_command(bot, manager, content, usage):
    assert usage in (await run(bot, manager, content)).reply


async def test_channels_in_other_servers_are_not_found(bot, manager):
    other = "C".ljust(26, "0")
    channel = {**create_channel(other, "secret"), "server": "T".ljust(26, "0")}
    add_server(bot, server_id="T".ljust(26, "0"), channels=[channel])

    for name in (other, f"<#{other}>", "secret"):
        message = await run(bot, manager, f"s!config suggestions {name}")
        assert message.reply == config_text.CHANNEL_NOT_FOUND


async def test_a_shared_channel_name_has_to_be_mentioned(bot, manager):
    channels = [create_channel(IDEAS, "ideas"), create_channel(RESULTS, "ideas")]
    add_server(bot, channels=channels)

    message = await run(bot, manager, "s!config suggestions ideas")

    assert message.reply == config_text.SEVERAL_CHANNELS


async def test_config_lists_missing_permissions_and_what_they_break(bot, manager):
    add_server(
        bot,
        roles={
            "BOTS": create_role(2, allow=ALL_NEEDED & ~Permission.MANAGE_MESSAGES),
            "MANAGERS": create_role(1, allow=MANAGE_SERVER),
        },
    )

    saved = (await run(bot, manager, "s!config suggestions ideas")).reply
    overview = (await run(bot, manager, "s!config")).reply

    for reply in (saved, overview):
        assert "- **Manage Messages:** People can vote both ways" in reply
        assert "React" not in reply


async def test_config_says_when_a_channel_is_gone(bot, manager):
    await run(bot, manager, "s!config suggestions ideas")
    add_server(bot, channels=[create_channel(RESULTS, "results")])
    bot.state.cache.delete_channel(IDEAS, CACHE_CONTEXT)

    assert f"Can't find <#{IDEAS}>" in (await run(bot, manager, "s!config")).reply


def test_the_longest_config_reply_fits_in_a_message():
    names = [str(permission.name) for permission in Permission]
    channels = [IDEAS, RESULTS, SERVER]
    reply = config_text.describe_config("x" * 10, *channels) + "".join(
        config_text.describe_missing_permissions(channel, names) for channel in channels
    )

    # Leaves room for the title and the request for Send Embeds in plain text
    assert len(reply.encode()) < 1800


async def test_nothing_is_saved_if_the_bot_cannot_answer(bot, manager):
    add_server(
        bot,
        roles={
            "BOTS": create_role(2, allow=Permission.VIEW_CHANNEL),
            "MANAGERS": create_role(1, allow=MANAGE_SERVER),
        },
    )

    message = await run(bot, manager, "s!config suggestions ideas")

    assert message.reply == error_text.CANNOT_ANSWER
    assert await get_rows(bot) == []


async def test_roles_made_since_connecting_are_fetched_once(bot, server, monkeypatch):
    member = add_member(bot, "NEW MANAGER", ["NEW"])
    parser = bot.state.parser
    role = parser.parse_role(create_role(3, allow=MANAGE_SERVER), "NEW", SERVER)
    fetch = AsyncMock(return_value=SimpleNamespace(roles={"NEW": role}))
    monkeypatch.setattr(bot, "fetch_server", fetch)

    assert "**Prefix:**" in (await run(bot, member, "s!config")).reply
    await run(bot, member, "s!config")

    fetch.assert_awaited_once_with(SERVER)


@pytest.mark.parametrize(
    ("channel", "roles", "is_missing"),
    [
        # A role's server-wide permission counts, and beats the channel's default
        ({}, {"BOTS": create_role(2, allow=Permission.REACT)}, False),
        (
            {"default_permissions": override(deny=Permission.REACT)},
            {"BOTS": create_role(2, allow=Permission.REACT)},
            False,
        ),
        # A channel's own setting for the role beats both
        (
            {"role_permissions": {"BOTS": override(deny=Permission.REACT)}},
            {"BOTS": create_role(2, allow=Permission.REACT)},
            True,
        ),
        ({"default_permissions": override(allow=Permission.REACT)}, {}, False),
        ({}, {}, True),
        # A lower rank number is a higher role, and wins
        (
            {},
            {
                "BOTS": create_role(2, allow=Permission.REACT),
                "HIGH": create_role(1, deny=Permission.REACT),
            },
            True,
        ),
    ],
)
async def test_channel_permissions_match_the_backend(bot, channel, roles, is_missing):
    server = add_server(
        bot,
        channels=[create_channel(IDEAS, "ideas", **channel)],
        roles=roles or {"UNUSED": create_role(9)},
    )
    member = add_member(bot, "BOT", ["BOTS", "HIGH"])

    missing = find_missing(server, server.channels[0], member, Permission.REACT)

    assert bool(missing) is is_missing


async def test_two_managers_can_set_up_a_new_server_at_once(bot):
    async def change(**values):
        async with create_session(bot.engine) as session:
            await ConfigService(session, bot.cache).save(SERVER, **values)

    await asyncio.gather(change(prefix="?"), change(approved_channel_id=RESULTS))

    (row,) = await get_rows(bot)
    assert (row.prefix, row.approved_channel_id) == ("?", RESULTS)


async def test_changing_a_setting_only_moves_updated_at(bot):
    async with create_session(bot.engine) as session:
        service = ConfigService(session, bot.cache)
        await service.set_prefix(SERVER, "?")
        (before,) = await get_rows(bot)
        await service.set_prefix(SERVER, "!")

    (after,) = await get_rows(bot)
    assert before.created_at == before.updated_at == after.created_at
    assert after.updated_at > before.updated_at


async def test_the_database_is_only_read_once(bot, monkeypatch):
    cache = MemoryConfigCache()
    async with create_session(bot.engine) as session:
        assert await ConfigService(session, cache).get(SERVER) == CachedConfig()
        assert not session.in_transaction()

        monkeypatch.setattr(session, "exec", AsyncMock(side_effect=AssertionError))
        assert await ConfigService(session, cache).get(SERVER) == CachedConfig()
