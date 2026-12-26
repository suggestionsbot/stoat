import logging
import os
import secrets
from collections.abc import AsyncIterator
from types import SimpleNamespace
from unittest.mock import PropertyMock

import pytest
import stoat
from linkd import Contexts
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from bot import container
from bot.cache.config import CachedConfig
from bot.client import SuggestionsBot
from bot.container import create_manager
from bot.database import create_engine, run_migrations
from bot.services.votes import DOWN, UP
from bot.settings import Settings, load_settings
from tests.servers import IDEAS, SERVER, add_member, add_server, run
from tests.suggestions import FakePlatform, vote

SERVER_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql://suggestions:suggestions@127.0.0.1:5432/suggestions",
)


@pytest.fixture
async def settings() -> AsyncIterator[Settings]:
    """Settings that point at an empty database, which is deleted afterwards."""
    name = f"test_{secrets.token_hex(6)}"
    server_url = make_url(SERVER_URL).set(drivername="postgresql+asyncpg")
    server = create_async_engine(server_url, isolation_level="AUTOCOMMIT")
    async with server.connect() as connection:
        await connection.execute(text(f"CREATE DATABASE {name}"))

    url = server_url.set(database=name).render_as_string(hide_password=False)
    yield load_settings({"STOAT_BOT_TOKEN": "token", "DATABASE_URL": url})

    async with server.connect() as connection:
        await connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))

    await server.dispose()


@pytest.fixture
async def engine(settings: Settings) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(settings)
    yield engine
    await engine.dispose()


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


@pytest.fixture
def platform(monkeypatch):
    platform = FakePlatform()
    monkeypatch.setattr(container, "Platform", lambda http: platform)
    return platform


@pytest.fixture
async def member(bot, server, platform):
    await bot.cache.set(SERVER, CachedConfig(suggestions_channel_id=IDEAS))
    return add_member(bot, "MEMBER", [])


@pytest.fixture
async def staff(bot, member, platform):
    """Someone who can resolve the one suggestion, which has two up votes and one down."""
    await run(bot, member, "s!suggest Frogs")
    for user_id, emoji in (("A", UP), ("B", UP), ("C", DOWN)):
        await vote(bot, platform, user_id, emoji)

    return add_member(bot, "STAFF", ["BOTS"])


@pytest.fixture
def restore_logging():
    root, bot = logging.getLogger(), logging.getLogger("bot")
    before = (root.handlers, root.level, bot.level)
    yield
    root.handlers = before[0]
    root.setLevel(before[1])
    bot.setLevel(before[2])
