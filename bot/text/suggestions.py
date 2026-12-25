import string
from datetime import datetime

# A card shares Stoat's 2,000 byte limit between everything on it
MAX_SUGGESTION_BYTES = 1000
MAX_NAME_BYTES = 40

SENT_TITLE = "Suggestion Sent"
NO_CHANNEL = (
    "This command requires a suggestions channel to use. Please ask a server manager "
    "to set one up with `config suggestions <channel>`."
)
LOST_CHANNEL = (
    "I can't find the suggestions channel. Please ask a server manager to check that it "
    "exists and that I have the **View Channel** permission there."
)
NO_IMAGES = "I don't support images in suggestions. Please send it again without them."
CANNOT_POST = (
    "I'm not allowed to post in the suggestions channel, so your suggestion wasn't sent. "
    "Please ask a server manager to check my permissions with `config`."
)
STOAT_FAILED = (
    "Stoat didn't accept your suggestion, so it wasn't sent. "
    "Please try again in a moment."
)


def describe_cooldown(seconds: int) -> str:
    unit = "second" if seconds == 1 else "seconds"
    return f"Ahh man so fast! You must wait {seconds} {unit} to run this command again."


def describe_too_long(excess: int) -> str:
    return (
        f"Your suggestion is too long. Please shorten it by {excess} characters. "
        "Emoji and accented letters count as more than one."
    )


def describe_sent(channel_id: str, link: str) -> str:
    return (
        f"Your suggestion has been sent to <#{channel_id}> to be voted on!\n\n"
        f"Please wait until it gets approved or rejected by a staff member.\n\n{link}"
    )


def describe_card_title(suggestion_id: str) -> str:
    return f"Suggestion ID: {suggestion_id}"


def describe_card(
    *, author_id: str, author_name: str, state: str, created_at: datetime, text: str
) -> str:
    # The suggestion goes last, as an unclosed code block would hide what's below it
    return (
        f"**Submitter**\n{describe_person(author_id, author_name)}\n\n"
        f"**Status**\n{state.capitalize()} | "
        f"Created <t:{int(created_at.timestamp())}:R>\n\n"
        f"**Suggestion**\n{show_link_addresses(text)}"
    )


def describe_person(user_id: str, name: str) -> str:
    return f"{escape_name(name)} (<@{user_id}>)"


def escape_name(name: str) -> str:
    """Make a name safe to put in Markdown, and shorten it if it is long."""
    escaped = ""
    for character in " ".join(name.split()):
        shown = f"\\{character}" if character in string.punctuation else character
        if len((escaped + shown).encode()) > MAX_NAME_BYTES:
            break

        escaped += shown

    return escaped


def show_link_addresses(text: str) -> str:
    """Stop Markdown links from hiding where they go, by making them plain text."""
    return text.replace("](", "] (").replace("]:", "] :")
