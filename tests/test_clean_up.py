import asyncio
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import func
from sqlmodel import select

from bot import client as client_module
from bot.database import create_session
from bot.logs import configure_logging
from bot.models import ServerConfig, Suggestion, SuggestionState
from bot.platform.errors import PlatformError
from bot.services import clean_up as clean_up_module
from tests.servers import SERVER
from tests.suggestions import Crash

OTHER = "O".ljust(26, "0")
RECENT = func.now() - timedelta(days=29)
EXPIRED = func.now() - timedelta(days=31)


@pytest.fixture(autouse=True)
def small_batches(monkeypatch):
    monkeypatch.setattr(clean_up_module, "BATCH_SIZE", 2)


async def add(bot, *rows):
    async with create_session(bot.engine) as session:
        session.add_all(rows)
        await session.commit()


def create_suggestion(sid, *, server_id=SERVER, **values):
    values = {"author_name": "Sam", "text": "Frogs", **values}
    return Suggestion(
        sID=sid, server_id=server_id, author_id="A", channel_id="C", **values
    )


async def add_servers(bot, **removed_at):
    names = {"server": SERVER, "other": OTHER}
    await add(
        bot,
        *(
            ServerConfig(server_id=names[name], prefix="?", removed_at=time)
            for name, time in removed_at.items()
        ),
    )


async def get_removed(bot):
    query = select(ServerConfig.server_id, ServerConfig.removed_at)
    async with create_session(bot.engine) as session:
        return dict((await session.exec(query)).all())


async def get_suggestions(bot):
    query = select(Suggestion).order_by(Suggestion.sID)
    async with create_session(bot.engine) as session:
        return (await session.exec(query)).all()


class Tomorrow(Exception):
    """Stops the daily task."""


async def clean_up(bot, *, days=1):
    sleep = asyncio.sleep
    waits = 0

    async def skip_day(seconds):
        nonlocal waits
        if seconds != client_module.CLEAN_UP_INTERVAL:
            await sleep(seconds)
            return

        waits += 1
        if waits == days:
            raise Tomorrow

    with patch.object(asyncio, "sleep", skip_day), pytest.raises(Tomorrow):
        await bot.clean_up_daily()


async def test_old_deleted_suggestions_are_wiped(bot, platform):
    deleted = {
        "state": SuggestionState.DELETED,
        "note": "Soon",
        "note_by_id": "STAFF",
        "note_by_name": "Sam",
        "reason": "No",
        "resolved_by_name": "Sam",
    }
    await add(
        bot,
        *(
            create_suggestion(f"old{number}", deleted_at=EXPIRED, **deleted)
            for number in range(5)
        ),
        create_suggestion("recent", deleted_at=RECENT, **deleted),
        create_suggestion("pending"),
    )

    await clean_up(bot)

    *old, pending, recent = await get_suggestions(bot)
    assert len(old) == 5
    for row in old:
        assert (row.text, row.note, row.reason) == ("", None, None)
        assert (row.author_name, row.note_by_name, row.resolved_by_name) == (
            "",
            None,
            None,
        )
        assert (row.author_id, row.note_by_id, row.state) == (
            "A",
            "STAFF",
            SuggestionState.DELETED,
        )

    assert (recent.text, recent.note, recent.author_name) == ("Frogs", "Soon", "Sam")
    assert (pending.text, pending.author_name) == ("Frogs", "Sam")


async def test_a_removed_server_is_deleted_after_30_days(bot, platform):
    await add_servers(bot, server=EXPIRED, other=RECENT)
    await add(
        bot,
        *(create_suggestion(f"mine{number}") for number in range(5)),
        create_suggestion("theirs", server_id=OTHER),
    )
    await bot.get_server_prefix(SERVER)

    await clean_up(bot)

    assert list(await get_removed(bot)) == [OTHER]
    assert [row.sID for row in await get_suggestions(bot)] == ["theirs"]
    assert await bot.cache.get(SERVER) is None


async def test_a_server_the_bot_is_still_in_is_kept(bot, platform):
    platform.servers = {SERVER}
    await add_servers(bot, server=EXPIRED)
    await add(bot, create_suggestion("mine"))

    await clean_up(bot)

    assert await get_removed(bot) == {SERVER: None}
    assert len(await get_suggestions(bot)) == 1


async def test_a_server_stoat_cannot_check_is_kept(bot, platform, monkeypatch):
    answers = AsyncMock(side_effect=[PlatformError(), False])
    monkeypatch.setattr(platform, "is_in_server", answers)
    await add_servers(bot, server=EXPIRED, other=EXPIRED)
    await add(bot, create_suggestion("mine"), create_suggestion("o", server_id=OTHER))

    await clean_up(bot)

    # Whichever was checked second is still deleted
    (kept,) = await get_removed(bot)
    assert [row.server_id for row in await get_suggestions(bot)] == [kept]


@pytest.mark.usefixtures("restore_logging")
async def test_a_failure_does_not_stop_the_next_run(bot, platform, monkeypatch, capsys):
    answers = AsyncMock(side_effect=[Crash, False])
    monkeypatch.setattr(platform, "is_in_server", answers)
    await add_servers(bot, server=EXPIRED)

    configure_logging("ERROR")

    await clean_up(bot, days=2)

    logged = capsys.readouterr().out
    assert "The daily clean up failed [handler=clean_up]" in logged
    assert await get_removed(bot) == {}


async def leave(bot, user_id="BOT"):
    event = SimpleNamespace(server_id=SERVER, user_id=user_id)
    await asyncio.create_task(bot.on_server_member_remove(event))


async def lose_server(bot):
    event = SimpleNamespace(server_id=SERVER)
    await asyncio.create_task(bot.on_server_delete(event))


async def join(bot):
    event = SimpleNamespace(server=SimpleNamespace(id=SERVER))
    await asyncio.create_task(bot.on_server_create(event))


async def connect(bot, *server_ids):
    servers = [SimpleNamespace(id=server_id) for server_id in server_ids]
    await asyncio.create_task(bot.on_ready(SimpleNamespace(servers=servers)))


@pytest.mark.parametrize("remove", [leave, lose_server])
async def test_leaving_and_joining_are_noticed(bot, platform, remove):
    await add_servers(bot, server=None, other=None)
    await leave(bot, user_id="SOMEONE")
    assert (await get_removed(bot))[SERVER] is None

    await remove(bot)
    first = await get_removed(bot)
    assert first[SERVER] is not None
    assert first[OTHER] is None

    # Stoat can send both events for one server
    await leave(bot)
    assert await get_removed(bot) == first

    await join(bot)
    assert await get_removed(bot) == {SERVER: None, OTHER: None}


async def test_connecting_catches_up_on_missed_changes(bot, platform):
    await add_servers(bot, server=None, other=RECENT)

    await connect(bot, OTHER)

    removed = await get_removed(bot)
    assert removed[SERVER] is not None
    assert removed[OTHER] is None

    # A reconnect must not restart the 30 days
    await connect(bot, OTHER)
    assert await get_removed(bot) == removed

    await connect(bot)
    assert (await get_removed(bot))[OTHER] is not None
