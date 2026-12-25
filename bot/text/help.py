from bot.text import links

TITLE = "Suggestions"
HELP_COMMAND = "Shows this message"
SUGGEST_COMMAND = "Sends a suggestion for people to vote on"
CONFIG_COMMANDS = {
    "config": "Shows the settings and any permissions I'm missing",
    "config suggestions <channel>": "Sets where suggestions are posted",
    "config approved <channel or off>": "Sets where approved suggestions go",
    "config rejected <channel or off>": "Sets where rejected suggestions go",
    "config prefix <prefix>": "Changes my prefix",
}

AI_NOTICE = (
    "This bot is an experiment in AI-assisted development. AI writes much of the code, "
    "and a human supervises it. Suggestions for Discord is a separate project."
)


def describe_commands(prefix: str) -> str:
    return "\n".join(
        [
            f"`{prefix}help` {HELP_COMMAND}",
            f"`{prefix}suggest <text>` {SUGGEST_COMMAND}",
            "",
            "**For people with Manage Server**",
            *(f"`{prefix}{usage}` {does}" for usage, does in CONFIG_COMMANDS.items()),
            "",
            f"**Documentation:** {links.DOCS}",
            f"**Report a bug:** {links.ISSUES}",
            f"**Questions and ideas:** {links.DISCUSSIONS}",
            f"**Source code:** {links.SOURCE_CODE}",
            "",
            AI_NOTICE,
        ]
    )
