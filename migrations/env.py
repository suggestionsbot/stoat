import asyncio
import os

from alembic import context
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import SQLModel

import bot.models  # noqa: F401
from bot.settings import read_database_url


def migrate(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=SQLModel.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def migrate_from_command_line() -> None:
    engine = create_async_engine(read_database_url(os.environ))
    async with engine.connect() as connection:
        await connection.run_sync(migrate)

    await engine.dispose()


existing_connection = context.config.attributes.get("connection")
if existing_connection is not None:
    # The bot passes the connection that holds its migration lock
    migrate(existing_connection)

else:
    asyncio.run(migrate_from_command_line())
