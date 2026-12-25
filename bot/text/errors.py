from bot.text import links

EXPECTED_TITLE = "Command Failed"
UNEXPECTED_TITLE = "Something went wrong"
MISSING_SEND_EMBEDS = (
    "I can't answer commands here without the **Send Embeds** permission. "
    "Please ask a server manager to give it to me."
)


def describe_unexpected_error(reference: str) -> str:
    return (
        f"Please report this at {links.ISSUES} and include this reference: "
        f"`{reference}`\n\nDon't post tokens or private messages."
    )
