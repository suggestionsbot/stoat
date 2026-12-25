from stoat.ext import commands

from bot.commands.config import show_config
from bot.commands.help import show_help
from bot.commands.resolve import approve, reject
from bot.commands.suggest import suggest

ALL_COMMANDS: tuple[commands.Command, ...] = (
    show_help,
    suggest,
    approve,
    reject,
    show_config,
)
