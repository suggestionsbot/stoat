from stoat.ext import commands

from bot.commands.help import show_help

ALL_COMMANDS: tuple[commands.Command, ...] = (show_help,)
