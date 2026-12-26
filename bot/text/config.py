TITLE = "Server Configuration"
SAVED_TITLE = "Configuration Updated"
USAGE = "[suggestions | approved | rejected | prefix]"

CHANNEL_NOT_FOUND = (
    "I can't find that text channel in this server. Mention it, such as "
    "`#suggestions`, and check that I have the **View Channel** permission there."
)
SEVERAL_CHANNELS = "More than one channel has that name. Please mention the one you want."

PERMISSIONS = {
    "VIEW_CHANNEL": ("View Channel", "I can't use this channel at all"),
    "READ_MESSAGE_HISTORY": (
        "Read Message History",
        "I can't count votes or update suggestions",
    ),
    "SEND_MESSAGES": ("Send Messages", "I can't post suggestions"),
    "SEND_EMBEDS": ("Send Embeds", "I can't post suggestions"),
    "REACT": ("React", "People can't vote"),
    "MANAGE_MESSAGES": (
        "Manage Messages",
        "People can vote both ways, and I can't tidy up resolved suggestions",
    ),
    "BYPASS_SLOWMODE": ("Bypass Slowmode", "Slowmode can stop me posting suggestions"),
    "USE_EXTERNAL_EMOJIS": (
        "Use External Emojis",
        "I can't post text with emoji from other servers",
    ),
}


def describe_config(
    prefix: str, suggestions: str | None, approved: str | None, rejected: str | None
) -> str:
    suggestions_channel = (
        f"<#{suggestions}>"
        if suggestions
        else f"Not set. Use `{prefix}config suggestions <channel>` to finish setting up"
    )
    approved_channel = f"<#{approved}>" if approved else "Same message"
    rejected_channel = f"<#{rejected}>" if rejected else "Same message"
    return (
        f"**Prefix:** `{prefix}`\n"
        f"**Suggestions channel:** {suggestions_channel}\n"
        f"**Approved suggestions:** {approved_channel}\n"
        f"**Rejected suggestions:** {rejected_channel}"
    )


def describe_suggestions_channel(channel_id: str) -> str:
    return f"New suggestions will be posted in <#{channel_id}>."


def describe_result_channel(decision: str, channel_id: str | None) -> str:
    if channel_id is None:
        return f"{decision} suggestions will stay in the same message."

    return f"{decision} suggestions will be moved to <#{channel_id}>."


def describe_prefix(prefix: str) -> str:
    return f"My prefix is now `{prefix}`. You can always mention me instead."


def describe_invalid_prefix(limit: int) -> str:
    return f"A prefix can be up to {limit} characters, without spaces or backticks."


def describe_lost_channel(channel_id: str) -> str:
    return (
        f"\n\n**Can't find <#{channel_id}>**\n"
        "It was deleted, or I don't have the **View Channel** permission there."
    )


def describe_missing_permissions(channel_id: str, names: list[str]) -> str:
    lines = [
        f"- **{title}:** {effect}"
        for title, effect in map(PERMISSIONS.__getitem__, names)
    ]
    return "\n".join([f"\n\n**Permissions I'm missing in <#{channel_id}>**", *lines])
