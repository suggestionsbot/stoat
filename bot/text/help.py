from bot.text import links

TITLE = "Suggestions"
HELP_COMMAND = "Shows this message"
SUGGEST_COMMAND = "Sends a suggestion for people to vote on"
STAFF_COMMANDS = {
    "approve <suggestion ID> [reason]": "Approves a suggestion",
    "reject <suggestion ID> [reason]": "Rejects a suggestion",
    "note <suggestion ID> <text>": "Adds a note to a suggestion, or replaces it",
    "removenote <suggestion ID>": "Removes the note from a suggestion",
}
STAFF_TIP = "You can also reply to a suggestion instead of typing its ID."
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
            "**For people with Manage Messages**",
            *(f"`{prefix}{usage}` {does}" for usage, does in STAFF_COMMANDS.items()),
            STAFF_TIP,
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
