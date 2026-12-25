import asyncio
import traceback

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import SQLModel, select

from bot import database
from bot.database import create_session, run_migrations
from bot.models import ServerConfig, Suggestion


async def list_tables(engine):
    async with engine.connect() as connection:
        return await connection.run_sync(lambda sync: inspect(sync).get_table_names())


async def test_migrations_match_the_models(engine):
    await run_migrations(engine)

    async with engine.connect() as connection:
        differences = await connection.run_sync(
            lambda sync: compare_metadata(
                MigrationContext.configure(sync), SQLModel.metadata
            )
        )

    assert differences == []


@pytest.mark.parametrize("table", SQLModel.metadata.sorted_tables, ids=str)
def test_every_table_has_timestamps(table):
    assert {"created_at", "updated_at"} <= set(table.columns.keys())


async def test_two_bots_can_migrate_at_the_same_time(engine):
    await asyncio.gather(run_migrations(engine), run_migrations(engine))

    assert "server_config" in await list_tables(engine)


async def test_a_failed_migration_changes_nothing(engine, monkeypatch):
    upgrade = database.upgrade_to_latest

    def fail_after_upgrading(connection):
        upgrade(connection)
        connection.execute(text("SELECT * FROM missing_table"))

    monkeypatch.setattr(database, "upgrade_to_latest", fail_after_upgrading)
    with pytest.raises(Exception, match="missing_table"):
        await run_migrations(engine)

    assert await list_tables(engine) == []


async def test_closing_a_session_does_not_commit(engine):
    await run_migrations(engine)
    async with create_session(engine) as session:
        session.add(ServerConfig(server_id="server"))
        await session.flush()

    async with create_session(engine) as session:
        assert (await session.exec(select(ServerConfig))).all() == []


async def test_a_server_only_has_one_config(engine):
    await run_migrations(engine)
    async with create_session(engine) as session:
        session.add_all([ServerConfig(server_id="a"), ServerConfig(server_id="a")])
        with pytest.raises(IntegrityError) as error:
            await session.commit()

    assert "parameters hidden" in str(error.value)


async def test_errors_never_include_what_people_wrote(engine):
    await run_migrations(engine)
    async with create_session(engine) as session:
        # Leaves out the server, so Postgres lists the whole row in its error
        session.add(Suggestion(sID="a1b2-c3d4", text="private words"))  # ty: ignore[missing-argument]
        with pytest.raises(IntegrityError) as error:
            await session.commit()

    logged = "".join(traceback.format_exception(error.value))
    assert "violates not-null constraint" in logged
    assert "private words" not in logged
