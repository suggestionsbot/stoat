import asyncio
import logging
from typing import Final

import stoat
from stoat.ext import commands

from bot.platform.messages import REQUEST_ERRORS
from bot.text import errors as error_text

log = logging.getLogger(__name__)

EMBED_COLOUR: Final = "#FFD663"
ERROR_COLOUR: Final = "#D63031"
SHORTEST_STAY: Final = 30
"""Seconds before an answer is deleted. Long ones stay for longer."""
READING_SPEED: Final = 10
"""Characters a second, which is slow enough for most people."""
# asyncio can drop a task that nothing refers to.
# shortcut: answers stay if the bot stops first, save them if that leaves too many
deletions: Final[set[asyncio.Task[None]]] = set()


async def reply(
    context: commands.Context,
    title: str,
    description: str,
    *,
    colour: str = EMBED_COLOUR,
    is_kept: bool = False,
) -> None:
    """Answer in an embed, or in plain text if the bot can't send embeds here.

    In a server, the answer is deleted once there has been time to read it, unless it is
    kept. Don't pass text written by users, as plain text can ping people.
    """
    embed = stoat.SendableEmbed(title=title, description=description, color=colour)
    try:
        answer = await context.channel.send(embeds=[embed])

    except stoat.Forbidden as error:
        if error.permission != "SendEmbeds":
            raise

        answer = await context.channel.send(
            f"**{title}**\n{description}\n\n{error_text.MISSING_SEND_EMBEDS}"
        )

    _, server_id = context.message.get_server()
    if server_id and not is_kept:
        delay = max(SHORTEST_STAY, len(description) / READING_SPEED)
        task = asyncio.create_task(delete_later(answer, delay))
        deletions.add(task)
        task.add_done_callback(deletions.discard)


async def delete_later(answer: stoat.Message, delay: float) -> None:
    await asyncio.sleep(delay)
    try:
        await answer.delete()

    except stoat.NotFound:
        # Someone else already deleted it
        return

    except REQUEST_ERRORS as error:
        log.warning("Couldn't delete an answer: %s", error)
