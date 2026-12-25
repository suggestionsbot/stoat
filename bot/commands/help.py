import linkd
from stoat.ext import commands

from bot.commands.injection import inject
from bot.commands.replies import reply
from bot.settings import Settings
from bot.text import help as help_text


@commands.command(name="help")
@inject
async def show_help(
    context: commands.Context, settings: Settings = linkd.INJECTED
) -> None:
    description = help_text.describe_commands(settings.default_prefix)
    await reply(context, help_text.TITLE, description)
