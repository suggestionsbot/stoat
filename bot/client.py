import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Final

import asyncpg
import stoat
from linkd import Contexts, DependencyInjectionManager, global_context_registry
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine
from stoat.ext import commands

from bot.cache.config import ConfigCache
from bot.commands import ALL_COMMANDS
from bot.commands.help import show_help
from bot.commands.permissions import check_bot_can_answer
from bot.commands.replies import ERROR_COLOUR, reply
from bot.connection import HeartbeatAdapter, QueueingHTTPClient, ReconnectingShard
from bot.database import create_session
from bot.errors import ExpectedError
from bot.events.deletions import handle_deleted_messages, handle_lost_channel
from bot.events.servers import (
    handle_joined_server,
    handle_left_server,
    handle_ready,
    run_clean_up,
)
from bot.events.votes import handle_vote
from bot.ids import generate_id
from bot.platform.messages import REQUEST_ERRORS
from bot.services.config import ConfigService
from bot.services.votes import VOTE_EMOJI
from bot.settings import Settings
from bot.telemetry import record_failure, rename, track
from bot.text import errors as error_text

log = logging.getLogger(__name__)

HANDLER_CONTEXT: Final = global_context_registry.register("bot.contexts.handler")
"""Each command and event gets its own."""
CLEAN_UP_INTERVAL: Final = 24 * 60 * 60
DATABASE_ERRORS: Final = (SQLAlchemyError, asyncpg.PostgresError, OSError)


class SuggestionsBot(commands.Bot):
    def __init__(
        self,
        settings: Settings,
        manager: DependencyInjectionManager,
        engine: AsyncEngine,
        cache: ConfigCache,
    ) -> None:
        super().__init__(
            settings.default_prefix,
            case_insensitive=True,
            strip_after_prefix=True,
            token=settings.bot_token,
            http=lambda _, state: QueueingHTTPClient(
                settings.bot_token, base=settings.api_url, state=state
            ),
            shard=lambda client, state: ReconnectingShard(
                settings.bot_token,
                adapter=HeartbeatAdapter(),
                base_url=settings.websocket_url,
                handler=stoat.ClientEventHandler(client),
                state=state,
            ),
        )
        self.default_prefix = settings.default_prefix
        self.manager = manager
        self.engine = engine
        self.cache = cache
        self.command_tasks: set[asyncio.Task[None]] = set()
        self.is_stopping = False
        self.add_check(log_command)
        self.add_check(check_bot_can_answer)
        for command in ALL_COMMANDS:
            self.add_command(command)

    async def on_ready(self, event: stoat.ReadyEvent, /) -> None:
        log.info("Connected to Stoat in %s servers", len(event.servers))
        await self.handle_event(
            "ready", handle_ready, [server.id for server in event.servers]
        )

    async def on_server_create(self, event: stoat.ServerCreateEvent, /) -> None:
        await self.handle_event(
            "server_create",
            handle_joined_server,
            event.server.id,
            server_id=event.server.id,
        )

    async def on_server_delete(self, event: stoat.ServerDeleteEvent, /) -> None:
        await self.handle_event(
            "server_delete",
            handle_left_server,
            event.server_id,
            server_id=event.server_id,
        )

    async def on_server_member_remove(
        self, event: stoat.ServerMemberRemoveEvent, /
    ) -> None:
        if self.me is not None and event.user_id == self.me.id:
            await self.handle_event(
                "server_member_remove",
                handle_left_server,
                event.server_id,
                server_id=event.server_id,
            )

    async def on_server_channel_create(
        self, event: stoat.ServerChannelCreateEvent, /
    ) -> None:
        # Stoat also sends this when the bot is let into a channel. stoat.py then leaves
        # it out of the server's list, so config couldn't find it
        channel = event.channel
        server = channel.get_server()
        if server is not None and channel.id not in server.channel_ids:
            server.channel_ids.append(channel.id)

    async def clean_up_daily(self) -> None:
        while True:
            with track("clean_up"):
                try:
                    async with (
                        self.manager.enter_context(Contexts.ROOT),
                        self.manager.enter_context(HANDLER_CONTEXT),
                    ):
                        await run_clean_up()

                except Exception as error:
                    # Anything that got past here would stop it for good
                    record_failure(error)
                    log.exception("The daily clean up failed")

            await asyncio.sleep(CLEAN_UP_INTERVAL)

    async def get_prefix(self, context: commands.Context, /) -> list[str]:
        _, server_id = context.message.get_server()
        prefix = await self.get_server_prefix(server_id) or self.default_prefix
        # Phones capitalise the first letter of a message
        capitalised = prefix[:1].upper() + prefix[1:]
        return commands.when_mentioned_or(prefix, capitalised)(context)

    async def get_server_prefix(self, server_id: str) -> str | None:
        if not server_id:
            return None

        try:
            async with create_session(self.engine) as session:
                return (await ConfigService(session, self.cache).get(server_id)).prefix

        except DATABASE_ERRORS as error:
            # Commands can then still reply that something is wrong
            log.warning("Couldn't load the prefix for %s: %s", server_id, error)
            return None

    async def invoke(self, context: commands.Context, /) -> None:
        if self.is_stopping or context.command is None:
            return

        self.track_command_task(asyncio.current_task())
        _, server_id = context.message.get_server()
        with track(
            context.command.qualified_name,
            server_id=server_id,
            channel_id=context.channel.id,
            message_id=context.message.id,
            user_id=context.author.id,
        ):
            try:
                async with (
                    self.manager.enter_context(Contexts.ROOT),
                    self.manager.enter_context(HANDLER_CONTEXT),
                ):
                    await super().invoke(context)

            except Exception as error:  # noqa: BLE001
                # stoat.py only reports errors from the command itself, not its checks
                wrapped = commands.CommandInvokeError(original=error)
                await context.command.dispatch_error(context, wrapped)

    async def on_message_react(self, event: stoat.MessageReactEvent, /) -> None:
        if event.emoji not in VOTE_EMOJI:
            return

        if self.me is not None and event.user_id == self.me.id:
            return

        # The user's ID is only recorded once the message turns out to be a suggestion
        await self.handle_event(
            "message_react",
            handle_vote,
            event,
            channel_id=event.channel_id,
            message_id=event.message_id,
        )

    async def on_message_delete(self, event: stoat.MessageDeleteEvent, /) -> None:
        await self.handle_event(
            "message_delete",
            handle_deleted_messages,
            [event.message_id],
            channel_id=event.channel_id,
            message_id=event.message_id,
        )

    async def on_message_delete_bulk(
        self, event: stoat.MessageDeleteBulkEvent, /
    ) -> None:
        await self.handle_event(
            "message_delete_bulk",
            handle_deleted_messages,
            event.message_ids,
            channel_id=event.channel_id,
        )

    async def on_channel_delete(self, event: stoat.ChannelDeleteEvent, /) -> None:
        # This waits for Stoat, and stoat.py only forgets the channel once this method
        # ends. By then the bot could have been let back in
        checking = self.handle_event(
            "channel_delete", handle_lost_channel, event, channel_id=event.channel_id
        )
        self.track_command_task(asyncio.create_task(checking))

    async def handle_event[T](
        self, name: str, handler: Callable[[T], Awaitable[None]], about: T, **ids: str
    ) -> None:
        if self.is_stopping:
            return

        self.track_command_task(asyncio.current_task())
        with track(name, **ids):
            try:
                async with (
                    self.manager.enter_context(Contexts.ROOT),
                    self.manager.enter_context(HANDLER_CONTEXT),
                ):
                    await handler(about)

            except DATABASE_ERRORS as error:
                record_failure(error)
                log.warning("%s failed: %s", name, error)

            except Exception as error:
                # stoat.py would log it too late to say what it was about
                record_failure(error)
                log.exception("%s failed", name)

    def dispatch(self, event: stoat.BaseEvent, /) -> asyncio.Task[None]:
        if isinstance(event, commands.CommandErrorEvent) and not is_expected(event.error):
            # The command is only being tracked until its error is handled elsewhere
            record_failure(get_cause(event.error))

        task = super().dispatch(event)
        if isinstance(
            event, commands.CommandCompletionEvent | commands.CommandErrorEvent
        ):
            self.track_command_task(task)

        return task

    def track_command_task(self, task: asyncio.Task[None] | None) -> None:
        if task is not None:
            self.command_tasks.add(task)
            task.add_done_callback(self.command_tasks.discard)

    async def finish_running_commands(self, timeout: float) -> None:  # noqa: ASYNC109
        """Stop taking new commands, and give the ones already running time to finish."""
        self.is_stopping = True
        try:
            async with asyncio.timeout(timeout):
                while self.command_tasks:
                    # A finished command starts another task to reply or clean up
                    await asyncio.wait(self.command_tasks)

        except TimeoutError:
            log.warning("Stopped with %s commands running", len(self.command_tasks))

    async def on_command_completion(
        self, event: commands.CommandCompletionEvent, /
    ) -> None:
        if event.context.command is not show_help:
            await delete_command_message(event.context.message)

    async def on_command_error(self, event: commands.CommandErrorEvent, /) -> None:
        await reply_to_error(event.context, event.error)


def log_command(context: commands.Context) -> bool:
    if context.command is not None:
        rename(context.command.qualified_name)

    author = context.author
    _, server_id = context.message.get_server()
    log.debug(
        "%s (%s) ran %s in %s",
        author.display_name or author.name,
        author.id,
        context.command,
        server_id or "a DM",
    )
    return True


def get_cause(error: commands.CommandError) -> Exception:
    return error.original if isinstance(error, commands.CommandInvokeError) else error


def is_expected(error: commands.CommandError) -> bool:
    return isinstance(get_cause(error), ExpectedError | commands.UserInputError)


async def reply_to_error(context: commands.Context, error: commands.CommandError) -> None:
    cause = get_cause(error)
    is_kept = False
    if isinstance(cause, ExpectedError):
        title, description = error_text.EXPECTED_TITLE, cause.message
        log.debug("Refused %s: %s", context.command, cause.message)

    elif isinstance(cause, commands.UserInputError) and context.command is not None:
        command = context.command
        title = error_text.EXPECTED_TITLE
        description = error_text.describe_usage(
            f"{command.qualified_name} {command.signature}".rstrip()
        )
        # Its message can quote what someone wrote
        log.debug("Refused %s: %s", command, type(cause).__name__)

    else:
        reference = generate_id()
        log.error(
            "%s failed with reference %s", context.command, reference, exc_info=cause
        )
        title = error_text.UNEXPECTED_TITLE
        description = error_text.describe_unexpected_error(reference)
        # They need the reference to report it
        is_kept = True

    try:
        await reply(context, title, description, colour=ERROR_COLOUR, is_kept=is_kept)

    except REQUEST_ERRORS as reply_error:
        log.log(
            get_log_level(reply_error),
            "Couldn't tell a user that %s failed: %s",
            context.command,
            reply_error,
        )


async def delete_command_message(message: stoat.Message) -> None:
    _, server_id = message.get_server()
    if not server_id:
        # A bot can't delete someone else's message in a DM
        return

    try:
        await message.delete()

    except REQUEST_ERRORS as error:
        log.log(
            get_log_level(error),
            "Couldn't delete a command message in %s: %s",
            server_id,
            error,
        )


def get_log_level(error: Exception) -> int:
    """A missing permission is for the server to fix, so it isn't a warning for us."""
    return logging.DEBUG if isinstance(error, stoat.Forbidden) else logging.WARNING
