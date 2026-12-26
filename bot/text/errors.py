from bot.text import links
from bot.text.config import PERMISSIONS

EXPECTED_TITLE = "Command Failed"
UNEXPECTED_TITLE = "Something went wrong"
MISSING_SEND_EMBEDS = (
    "I'm also missing the **Send Embeds** permission in this channel. "
    "Please ask a server manager to give it to me."
)

SERVER_ONLY = "This command only works in a server."
STAFF_ONLY = "You need the **Manage Messages** permission to use this command."
MANAGERS_ONLY = "You need the **Manage Server** permission to use this command."
CANNOT_ANSWER = (
    "I need the **View Channel** and **Send Messages** permissions in this channel. "
    "Please ask a server manager to give them to me."
)


def describe_needed_permissions(channel_id: str, names: list[str]) -> str:
    titles = ", ".join(f"**{PERMISSIONS[name][0]}**" for name in names)
    return (
        f"I'm missing these permissions in <#{channel_id}>: {titles}. "
        "Please ask a server manager to give them to me."
    )


def describe_usage(command: str) -> str:
    return f"That isn't how this command works. Use it like this: `{command}`"


def describe_unexpected_error(reference: str) -> str:
    return (
        f"Please report this at {links.ISSUES} and include this reference: "
        f"`{reference}`\n\nDon't post tokens or private messages."
    )
