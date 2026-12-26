import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import stoat
from sqlmodel import select

from bot.cache.config import CachedConfig, MemoryConfigCache
from bot.commands.permissions import Permission, find_missing
from bot.database import create_session
from bot.models import ServerConfig
from bot.services.config import ConfigService
from bot.text import config as config_text
from bot.text import errors as error_text
from tests.servers import (
    ALL_NEEDED,
    CACHE_CONTEXT,
    IDEAS,
    MANAGE_SERVER,
    RESULTS,
    SERVER,
    add_member,
    add_server,
    create_channel,
    create_role,
    override,
    run,
)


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


async def test_a_space_after_config_is_ignored(bot, manager):
    assert "**Prefix:**" in (await run(bot, manager, "s!config ")).reply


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


@pytest.mark.parametrize("name", ["private", "<#{}>"])
async def test_a_channel_the_bot_was_just_let_into_is_found(bot, manager, name):
    channel_id = "P".ljust(26, "0")
    channel = bot.state.parser.parse_channel(create_channel(channel_id, "private"))
    await bot.dispatch(
        stoat.ServerChannelCreateEvent(
            shard=SimpleNamespace(state=bot.state),  # ty: ignore[invalid-argument-type]
            channel=channel,
        )
    )

    await run(bot, manager, f"s!config suggestions {name.format(channel_id)}")

    (row,) = await get_rows(bot)
    assert row.suggestions_channel_id == channel_id


async def test_a_shared_channel_name_has_to_be_mentioned(bot, manager):
    channels = [create_channel(IDEAS, "ideas"), create_channel(RESULTS, "ideas")]
    add_server(bot, channels=channels)

    message = await run(bot, manager, "s!config suggestions ideas")

    assert message.reply == config_text.SEVERAL_CHANNELS


async def test_config_lists_missing_permissions_and_what_they_break(bot, manager):
    missing = Permission.MANAGE_MESSAGES | Permission.USE_EXTERNAL_EMOJIS
    add_server(
        bot,
        roles={
            "BOTS": create_role(2, allow=ALL_NEEDED & ~missing),
            "MANAGERS": create_role(1, allow=MANAGE_SERVER),
        },
    )

    saved = (await run(bot, manager, "s!config suggestions ideas")).reply
    overview = (await run(bot, manager, "s!config")).reply

    for reply in (saved, overview):
        assert "- **Manage Messages:** People can vote both ways" in reply
        assert "- **Use External Emojis:** I can't post text" in reply
        assert "React" not in reply


async def test_config_checks_what_notes_need_in_result_channels(bot, manager):
    closed = {"BOTS": override(deny=Permission.READ_MESSAGE_HISTORY)}
    results = create_channel(RESULTS, "results", role_permissions=closed)
    add_server(bot, channels=[create_channel(IDEAS, "ideas"), results])

    saved = (await run(bot, manager, "s!config approved results")).reply
    overview = (await run(bot, manager, "s!config")).reply

    assert "- **Read Message History:**" in saved
    assert "- **Read Message History:**" in overview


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


async def test_a_change_made_while_loading_is_not_hidden_by_the_old_settings(bot):
    changing = None

    class SlowCache(MemoryConfigCache):
        async def set(self, server_id, config):
            nonlocal changing
            if changing is None:
                changing = asyncio.create_task(change())
                await asyncio.wait({changing}, timeout=0.3)

            await super().set(server_id, config)

    cache = SlowCache()

    async def change():
        async with create_session(bot.engine) as session:
            await ConfigService(session, cache).set_prefix(SERVER, "?")

    async with create_session(bot.engine) as session:
        service = ConfigService(session, cache)
        await service.get(SERVER)
        assert changing is not None
        await changing

        assert (await service.get(SERVER)).prefix == "?"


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
