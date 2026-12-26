import asyncio
import logging
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, PropertyMock

import linkd
import pytest
import stoat
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession
from stoat.ext import commands

from bot import client as client_module
from bot.cache.config import CachedConfig, ConfigCache
from bot.client import SuggestionsBot
from bot.commands import replies
from bot.commands.injection import inject
from bot.container import create_manager
from bot.errors import ExpectedError
from bot.settings import load_settings
from bot.text import errors as error_text
from bot.text import help as help_text
from bot.text import links

SETTINGS = load_settings(
    {"STOAT_BOT_TOKEN": "token", "DATABASE_URL": "postgresql://localhost/unused"}
)


def create_http_error(
    status=403, error_type="MissingPermission", permission="SendMessage"
):
    response = SimpleNamespace(status=status, reason="")
    return stoat.Forbidden(response, {"type": error_type, "permission": permission})  # ty: ignore[invalid-argument-type]


def create_message(content="s!help", *, server_id="SERVER", bot=None, webhook=None):
    author = SimpleNamespace(id="AUTHOR", name="sam", display_name="Sam", bot=bot)
    return SimpleNamespace(
        id="MESSAGE",
        content=content,
        author_id=author.id,
        attachments=[],
        state=None,
        webhook=webhook,
        get_author=lambda: author,
        get_server=lambda: (None, server_id),
        channel=SimpleNamespace(id="CHANNEL", send=AsyncMock()),
        delete=AsyncMock(),
    )


def use_as_help(monkeypatch, client, handler):
    """Swap the help command for a handler that does what the test needs."""
    command = commands.command(name="help")(handler)
    monkeypatch.setitem(client.all_commands, "help", command)
    return command


async def do_nothing(context):
    pass


def fail_with(error):
    async def handler(context):
        raise error

    return handler


@pytest.fixture
async def client(monkeypatch):
    me = PropertyMock(return_value=SimpleNamespace(id="BOT"))
    monkeypatch.setattr(SuggestionsBot, "me", me)
    manager = create_manager(SETTINGS)
    async with manager.enter_context(linkd.Contexts.ROOT) as root:
        # Saves needing a database
        await (await root.get(ConfigCache)).set("SERVER", CachedConfig())
        yield await root.get(SuggestionsBot)

    await manager.close()


async def send(client, message):
    await asyncio.create_task(
        client.on_message_create(SimpleNamespace(message=message, shard=None))
    )
    while client.command_tasks:
        await asyncio.wait(client.command_tasks)


def get_reply(message):
    message.channel.send.assert_awaited_once()
    return message.channel.send.await_args.kwargs["embeds"][0]


@pytest.mark.parametrize("content", ["s!help", "S!Help", "s! help", "<@BOT> help"])
async def test_help(client, content):
    message = create_message(content)

    await send(client, message)

    reply = get_reply(message)
    assert reply.description.startswith("`s!help` Shows this message")
    assert links.SOURCE_CODE in reply.description
    assert len(reply.description.encode()) < 2000
    message.delete.assert_not_awaited()


async def test_a_phone_only_capitalises_the_first_letter_of_the_prefix(client):
    await client.cache.set("SERVER", CachedConfig(prefix="myBot!"))
    context = SimpleNamespace(bot=client, message=create_message())

    prefixes = await client.get_prefix(context)

    assert {"myBot!", "MyBot!"} <= set(prefixes)


async def test_command_messages_are_only_deleted_in_servers(client, monkeypatch):
    use_as_help(monkeypatch, client, do_nothing)
    in_server, in_dm = create_message(), create_message(server_id="")

    await send(client, in_server)
    await send(client, in_dm)

    in_server.delete.assert_awaited_once()
    in_dm.delete.assert_not_awaited()


@pytest.mark.parametrize(
    ("error", "level"),
    [(create_http_error(), "DEBUG"), (TimeoutError(), "WARNING")],
)
async def test_failing_to_delete_the_command_is_only_logged(
    client, monkeypatch, caplog, error, level
):
    caplog.set_level(logging.DEBUG, "bot")
    use_as_help(monkeypatch, client, do_nothing)
    message = create_message()
    message.delete.side_effect = error

    await send(client, message)

    (record,) = [each for each in caplog.records if "Couldn't" in each.message]
    assert "delete a command message in SERVER" in record.message
    # Only the server can fix a missing permission
    assert record.levelname == level


@pytest.mark.parametrize(
    "message",
    [
        create_message(bot=object()),
        create_message(webhook=object()),
        create_message("s!unknown"),
        create_message("hello"),
    ],
)
async def test_other_messages_are_ignored(client, message):
    await send(client, message)

    message.channel.send.assert_not_awaited()
    message.delete.assert_not_awaited()


async def test_commands_are_logged_with_a_name_and_id(client, caplog):
    caplog.set_level(logging.DEBUG, "bot")

    await send(client, create_message("s!help private text"))

    assert "Sam (AUTHOR) ran help in SERVER" in caplog.text
    assert "private text" not in caplog.text


async def test_expected_errors_are_shown_and_the_command_is_kept(client, monkeypatch):
    use_as_help(monkeypatch, client, fail_with(ExpectedError("Too long")))
    message = create_message()

    await send(client, message)

    assert get_reply(message).description == "Too long"
    message.delete.assert_not_awaited()


async def test_unexpected_errors_share_a_reference_with_the_logs(
    client, monkeypatch, caplog
):
    monkeypatch.setattr(client_module, "generate_id", lambda: "a1b2-c3d4")
    use_as_help(monkeypatch, client, fail_with(RuntimeError("internal detail")))
    message = create_message()

    await send(client, message)

    reply = get_reply(message)
    assert "a1b2-c3d4" in reply.description
    assert "issues" in reply.description
    assert "internal detail" not in reply.description
    assert "help failed with reference a1b2-c3d4" in caplog.text
    assert "internal detail" in caplog.text


async def test_without_send_embeds_the_answer_is_plain_text_and_asks_for_it(client):
    message = create_message()
    error = create_http_error(permission="SendEmbeds")
    message.channel.send.side_effect = [error, None]

    await send(client, message)

    (content,) = message.channel.send.await_args.args
    assert content.startswith(f"**{help_text.TITLE}**\n`s!help` Shows this message")
    assert content.endswith(error_text.MISSING_SEND_EMBEDS)


async def send_and_wait(client, monkeypatch, message, error=None):
    """Return the bot's answer after giving it the chance to delete it."""
    monkeypatch.setattr(replies, "SHORTEST_STAY", 0)
    monkeypatch.setattr(replies, "READING_SPEED", float("inf"))
    answer = SimpleNamespace(delete=AsyncMock(side_effect=error))
    message.channel.send.return_value = answer
    earlier = set(replies.deletions)
    await send(client, message)
    if new := replies.deletions - earlier:
        await asyncio.wait(new, timeout=5)

    message.channel.send.assert_awaited_once()
    return answer


async def test_help_is_kept(client, monkeypatch):
    answer = await send_and_wait(client, monkeypatch, create_message())

    answer.delete.assert_not_awaited()


async def test_answers_in_dms_are_kept(client, monkeypatch):
    use_as_help(monkeypatch, client, fail_with(ExpectedError("Too long")))
    message = create_message(server_id="")

    answer = await send_and_wait(client, monkeypatch, message)

    answer.delete.assert_not_awaited()


async def test_answers_are_deleted_apart_from_unexpected_errors(client, monkeypatch):
    use_as_help(monkeypatch, client, fail_with(ExpectedError("Too long")))
    expected = await send_and_wait(client, monkeypatch, create_message())
    use_as_help(monkeypatch, client, fail_with(RuntimeError))
    unexpected = await send_and_wait(client, monkeypatch, create_message())

    expected.delete.assert_awaited_once()
    unexpected.delete.assert_not_awaited()


async def test_failing_to_delete_an_answer_is_only_logged(client, monkeypatch, caplog):
    use_as_help(monkeypatch, client, fail_with(ExpectedError("Too long")))
    await send_and_wait(client, monkeypatch, create_message(), create_http_error())

    assert "Couldn't delete an answer" in caplog.text


@pytest.mark.parametrize(("length", "delay"), [(10, 30), (300, 30), (900, 90)])
async def test_long_answers_stay_for_longer(monkeypatch, length, delay):
    delete_later = AsyncMock()
    monkeypatch.setattr(replies, "delete_later", delete_later)
    message = create_message()
    context: Any = SimpleNamespace(message=message, channel=message.channel)

    await replies.reply(context, "Title", "a" * length)

    delete_later.assert_called_once_with(message.channel.send.return_value, delay)


async def test_being_unable_to_reply_is_only_logged(client, caplog):
    caplog.set_level(logging.DEBUG, "bot")
    message = create_message()
    message.channel.send.side_effect = create_http_error()

    await send(client, message)

    (record,) = [each for each in caplog.records if "Couldn't" in each.message]
    assert "tell a user that help failed" in record.message
    assert record.levelname == "DEBUG"


async def test_misused_commands_show_how_to_use_them(client, monkeypatch, caplog):
    async def handler(context, *, text: str):
        pytest.fail("The text is missing")

    caplog.set_level(logging.DEBUG, "bot")
    use_as_help(monkeypatch, client, handler)
    message = create_message()

    await send(client, message)

    assert "`help <text>`" in get_reply(message).description
    assert "Refused help: MissingRequiredArgument" in caplog.text
    assert "failed with reference" not in caplog.text


async def test_a_broken_database_still_gets_an_answer(client, caplog):
    message = create_message(server_id="NOT CACHED")
    client.engine = create_async_engine("postgresql+asyncpg://127.0.0.1:1/unused")

    await send(client, message)

    get_reply(message)
    assert "Couldn't load the prefix for NOT CACHED" in caplog.text


async def test_errors_in_a_check_are_reported_too(client, monkeypatch, caplog):
    async def handler(context):
        pytest.fail("The check should have stopped this")

    def broken_check(context):
        msg = "check broke"
        raise RuntimeError(msg)

    use_as_help(monkeypatch, client, handler).add_check(broken_check)
    message = create_message()

    await send(client, message)

    assert "Something went wrong" in get_reply(message).title
    assert "check broke" in caplog.text


async def test_commands_get_their_own_session_and_the_users_text(client, monkeypatch):
    calls = []

    @inject
    async def handler(context, *, text: str, session: AsyncSession = linkd.INJECTED):
        calls.append((text, session))

    use_as_help(monkeypatch, client, handler)

    await send(client, create_message('s!help It\'s "two"  words\nand a line'))
    await send(client, create_message("s!help second"))

    (first_text, first_session), (second_text, second_session) = calls
    assert first_text == 'It\'s "two"  words\nand a line'
    assert second_text == "second"
    assert isinstance(first_session, AsyncSession)
    assert first_session is not second_session


async def test_stopping_waits_for_commands_and_their_clean_up(client, monkeypatch):
    started = asyncio.Event()

    async def slow_command(context):
        started.set()
        await asyncio.sleep(0.05)

    use_as_help(monkeypatch, client, slow_command)
    message = create_message()
    event = SimpleNamespace(message=message, shard=None)
    running = asyncio.create_task(client.on_message_create(event))
    await started.wait()

    await client.finish_running_commands(timeout=5)

    assert running.done()
    message.delete.assert_awaited_once()

    ignored = create_message()
    await send(client, ignored)
    ignored.delete.assert_not_awaited()


async def test_stopping_gives_up_on_a_stuck_command(client, monkeypatch, caplog):
    started = asyncio.Event()

    async def stuck_command(context):
        started.set()
        await asyncio.Event().wait()

    use_as_help(monkeypatch, client, stuck_command)
    event = SimpleNamespace(message=create_message(), shard=None)
    running = asyncio.create_task(client.on_message_create(event))
    await started.wait()

    await client.finish_running_commands(timeout=0.05)

    assert "Stopped with 1 commands running" in caplog.text
    running.cancel()
