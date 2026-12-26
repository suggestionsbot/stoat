import asyncio
import logging
import os
import signal
import sys
from typing import Final

import stoat
from linkd import Contexts
from sqlalchemy.ext.asyncio import AsyncEngine

from bot.client import SuggestionsBot
from bot.container import create_manager
from bot.database import run_migrations
from bot.logs import configure_logging
from bot.settings import InvalidSettings, Settings, load_settings
from bot.telemetry import configure_telemetry

log = logging.getLogger(__name__)

COMMAND_TIMEOUT: Final = 8
"""Docker kills the container 10 seconds after asking it to stop."""


class ConnectionEnded(Exception):
    """Stoat logged the bot out, so it can't carry on."""


def main() -> None:
    try:
        settings = load_settings(os.environ)

    except InvalidSettings as error:
        sys.exit(f"Invalid settings: {error}")

    configure_logging(settings.log_level)
    if settings.is_telemetry_on:
        configure_telemetry()

    try:
        asyncio.run(run_bot(settings))

    except stoat.AuthenticationError:
        log.critical("Stoat rejected STOAT_BOT_TOKEN")
        sys.exit(1)

    except KeyboardInterrupt:
        log.info("Stopped")

    except Exception:
        # Python would only print it, so telemetry would never say why the bot stopped
        log.critical("Stopped by an error", exc_info=True)
        sys.exit(1)


async def run_bot(settings: Settings) -> None:
    manager = create_manager(settings)
    try:
        async with manager.enter_context(Contexts.ROOT) as root:
            await run_migrations(await root.get(AsyncEngine))
            await run_until_stopped(await root.get(SuggestionsBot))

    finally:
        await manager.close()


async def run_until_stopped(client: SuggestionsBot) -> None:
    stop_requested = asyncio.Event()
    listen_for_stop_signals(stop_requested)

    connection = asyncio.create_task(client.start())
    clean_up = asyncio.create_task(client.clean_up_daily())
    stopping = asyncio.create_task(stop_requested.wait())
    try:
        await asyncio.wait({connection, stopping}, return_when=asyncio.FIRST_COMPLETED)
        if stop_requested.is_set():
            log.info("Stopping")
            return

        await connection
        msg = "Stoat ended the connection"
        raise ConnectionEnded(msg)

    finally:
        stopping.cancel()
        clean_up.cancel()
        await asyncio.wait({clean_up})
        await client.finish_running_commands(COMMAND_TIMEOUT)
        await close_client(client, connection)


async def close_client(client: SuggestionsBot, connection: asyncio.Task[None]) -> None:
    # Cancelling first stops the connection from trying to reconnect
    connection.cancel()
    await asyncio.wait({connection})
    if not connection.cancelled():
        # Otherwise asyncio logs an error if the bot is stopped while logging in
        connection.exception()

    await client.close()


def listen_for_stop_signals(stop_requested: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()
    for stop_signal in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(stop_signal, stop_requested.set)

        except NotImplementedError:
            # Windows can't do this, but Ctrl+C still raises KeyboardInterrupt there
            return
