import logging
from pathlib import Path
from typing import Final

import asyncpg
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, ExceptionContext, event, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.settings import Settings

log = logging.getLogger(__name__)

ALEMBIC_CONFIG: Final = Path(__file__).parent.parent / "alembic.ini"
MIGRATION_LOCK: Final = 7_864_283
"""Any number works, as long as every copy of the bot uses the same one."""


def create_engine(settings: Settings) -> AsyncEngine:
    # Database errors get logged, and their parameters can hold what people wrote
    engine = create_async_engine(
        settings.database_url, hide_parameters=True, pool_pre_ping=True
    )
    event.listen(engine.sync_engine, "handle_error", hide_error_details)
    return engine


def hide_error_details(context: ExceptionContext) -> None:
    """Postgres can put a whole row in an error, which hide_parameters misses."""
    cause = context.original_exception.__cause__
    if isinstance(cause, asyncpg.PostgresError):
        cause.detail = None  # ty: ignore[missing-attribute]


def create_session(engine: AsyncEngine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def run_migrations(engine: AsyncEngine) -> None:
    """Upgrade to the latest migration. Nothing is changed if any of them fail."""
    async with engine.begin() as connection:
        await connection.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": MIGRATION_LOCK}
        )
        await connection.run_sync(upgrade_to_latest)

    log.info("Database is up to date")


def upgrade_to_latest(connection: Connection) -> None:
    config = Config(ALEMBIC_CONFIG)
    config.attributes["connection"] = connection
    command.upgrade(config, "head")
