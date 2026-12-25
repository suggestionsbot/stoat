from typing import Final

import stoat
from stoat.ext import commands

from bot.text import errors as error_text

EMBED_COLOUR: Final = "#FFD663"
ERROR_COLOUR: Final = "#D63031"


async def reply(
    context: commands.Context, title: str, description: str, *, colour: str = EMBED_COLOUR
) -> None:
    """Answer in an embed, or in plain text if the bot can't send embeds here.

    Don't pass text written by users, as plain text can ping people.
    """
    embed = stoat.SendableEmbed(title=title, description=description, color=colour)
    try:
        await context.channel.send(embeds=[embed])

    except stoat.Forbidden as error:
        if error.permission != "SendEmbeds":
            raise

        await context.channel.send(
            f"**{title}**\n{description}\n\n{error_text.MISSING_SEND_EMBEDS}"
        )
