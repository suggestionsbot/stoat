import os
import secrets
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from bot.settings import Settings, load_settings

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
    from bot.database import create_engine

    engine = create_engine(settings)
    yield engine
    await engine.dispose()
