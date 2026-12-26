import linkd
from stoat.ext import commands

from bot.commands.injection import inject
from bot.commands.replies import reply
from bot.services.config import ConfigService
from bot.settings import Settings
from bot.text import help as help_text


@commands.command(name="help")
@inject
async def show_help(
    context: commands.Context,
    config: ConfigService = linkd.INJECTED,
    settings: Settings = linkd.INJECTED,
) -> None:
    prefix = settings.default_prefix
    if context.server is not None:
        prefix = (await config.get(context.server.id)).prefix or prefix

    description = help_text.describe_commands(prefix)
    await reply(context, help_text.TITLE, description, is_kept=True)
