import asyncio
import logging
from typing import Final

import aiohttp
import stoat
from linkd import Contexts, DependencyInjectionManager, global_context_registry
from stoat.ext import commands

from bot.commands import ALL_COMMANDS
from bot.commands.replies import ERROR_COLOUR, reply
from bot.connection import HeartbeatAdapter, ReconnectingShard
from bot.errors import ExpectedError
from bot.ids import generate_id
from bot.settings import Settings
from bot.text import errors as error_text

log = logging.getLogger(__name__)

COMMAND_CONTEXT: Final = global_context_registry.register("bot.contexts.command")
REQUEST_ERRORS: Final = (stoat.HTTPException, aiohttp.ClientError, OSError)


class SuggestionsBot(commands.Bot):
    def __init__(self, settings: Settings, manager: DependencyInjectionManager) -> None:
        prefix = settings.default_prefix
        super().__init__(
            # Phones capitalise the first letter of a message
            commands.when_mentioned_or(prefix, prefix[:1].upper() + prefix[1:]),
            case_insensitive=True,
            strip_after_prefix=True,
            token=settings.bot_token,
            http_base=settings.api_url,
            shard=lambda client, state: ReconnectingShard(
                settings.bot_token,
                adapter=HeartbeatAdapter(),
                base_url=settings.websocket_url,
                handler=stoat.ClientEventHandler(client),
                state=state,
            ),
        )
        self.manager = manager
        self.command_tasks: set[asyncio.Task[None]] = set()
        self.is_stopping = False
        for command in ALL_COMMANDS:
            self.add_command(command)

    async def on_ready(self, event: stoat.ReadyEvent, /) -> None:
        log.info("Connected to Stoat in %s servers", len(event.servers))

    async def invoke(self, context: commands.Context, /) -> None:
        if self.is_stopping or context.command is None:
            return

        self.track_command_task(asyncio.current_task())
        log_command(context)
        try:
            async with (
                self.manager.enter_context(Contexts.ROOT),
                self.manager.enter_context(COMMAND_CONTEXT),
            ):
                await super().invoke(context)

        except Exception as error:  # noqa: BLE001
            # stoat.py only reports errors from the command itself, not from its checks
            wrapped = commands.CommandInvokeError(original=error)
            await context.command.dispatch_error(context, wrapped)

    def dispatch(self, event: stoat.BaseEvent, /) -> asyncio.Task[None]:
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
        await delete_command_message(event.context.message)

    async def on_command_error(self, event: commands.CommandErrorEvent, /) -> None:
        await reply_to_error(event.context, event.error)


def log_command(context: commands.Context) -> None:
    author = context.author
    _, server_id = context.message.get_server()
    log.debug(
        "%s (%s) ran %s in %s",
        author.display_name or author.name,
        author.id,
        context.command,
        server_id or "a DM",
    )


async def reply_to_error(context: commands.Context, error: commands.CommandError) -> None:
    cause = error.original if isinstance(error, commands.CommandInvokeError) else error
    if isinstance(cause, ExpectedError):
        title, description = error_text.EXPECTED_TITLE, cause.message

    else:
        reference = generate_id()
        log.error(
            "%s failed with reference %s", context.command, reference, exc_info=cause
        )
        title = error_text.UNEXPECTED_TITLE
        description = error_text.describe_unexpected_error(reference)

    try:
        await reply(context, title, description, colour=ERROR_COLOUR)

    except REQUEST_ERRORS as reply_error:
        log.warning(
            "Couldn't tell a user that %s failed: %s", context.command, reply_error
        )


async def delete_command_message(message: stoat.Message) -> None:
    _, server_id = message.get_server()
    if not server_id:
        # A bot can't delete someone else's message in a DM
        return

    try:
        await message.delete()

    except REQUEST_ERRORS as error:
        log.warning("Couldn't delete a command message in %s: %s", server_id, error)
