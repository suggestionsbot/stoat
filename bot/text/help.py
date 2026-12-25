from bot.text import links

TITLE = "Suggestions"
HELP_COMMAND = "Shows this message"

AI_NOTICE = (
    "This bot is an experiment in AI-assisted development. AI writes much of the code, "
    "and a human supervises it. Suggestions for Discord is a separate project."
)


def describe_commands(prefix: str) -> str:
    return "\n".join(
        [
            f"`{prefix}help` {HELP_COMMAND}",
            "",
            f"**Documentation:** {links.DOCS}",
            f"**Report a bug:** {links.ISSUES}",
            f"**Questions and ideas:** {links.DISCUSSIONS}",
            f"**Source code:** {links.SOURCE_CODE}",
            "",
            AI_NOTICE,
        ]
    )
