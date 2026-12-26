import string
from datetime import datetime

from bot.models import Suggestion

# A card shares Stoat's 2,000 byte limit between everything on it
MAX_SUGGESTION_BYTES = 1000
MAX_REASON_BYTES = 250
MAX_NOTE_BYTES = 250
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


def describe_too_long(what: str, excess: int) -> str:
    return (
        f"Your {what} is too long. Please shorten it by {excess} characters. "
        "Emoji and accented letters count as more than one."
    )


def describe_sent(channel_id: str, link: str) -> str:
    return (
        f"Your suggestion has been sent to <#{channel_id}> to be voted on!\n\n"
        f"Please wait until it gets approved or rejected by a staff member.\n\n{link}"
    )


def describe_card_title(suggestion_id: str) -> str:
    return f"Suggestion ID: {suggestion_id}"


def describe_card(suggestion: Suggestion) -> str:
    status = (
        f"{suggestion.state.capitalize()} | Created {tell_time(suggestion.created_at)}"
    )
    parts = [
        ("Submitter", describe_person(suggestion.author_id, suggestion.author_name)),
    ]
    if (
        suggestion.resolved_by_id
        and suggestion.resolved_by_name
        and suggestion.claimed_at
    ):
        status += f" | Resolved {tell_time(suggestion.claimed_at)}"
        staff = describe_person(suggestion.resolved_by_id, suggestion.resolved_by_name)
        results = describe_results(suggestion.up_votes or 0, suggestion.down_votes or 0)
        parts += [("Status", status), ("Resolved By", staff), ("Results", results)]

    else:
        parts.append(("Status", status))

    if suggestion.note_by_id and suggestion.note_by_name:
        staff = describe_person(suggestion.note_by_id, suggestion.note_by_name)
        parts.append(("Moderator", staff))

    # What people wrote goes last, as an unclosed code block would hide what's below it
    if suggestion.reason:
        parts.append(("Resolution Note", show_link_addresses(suggestion.reason)))

    if suggestion.note:
        parts.append(("Moderator Note", show_link_addresses(suggestion.note)))

    parts.append(("Suggestion", show_link_addresses(suggestion.text)))
    return join_parts(parts)


def join_parts(parts: list[tuple[str, str]]) -> str:
    return "\n\n".join(f"**{heading}**\n{text}" for heading, text in parts)


def tell_time(time: datetime) -> str:
    return f"<t:{int(time.timestamp())}:R>"


def describe_results(up: int, down: int) -> str:
    if up + down == 0:
        return "No votes"

    approval = round(100 * up / (up + down))
    return f"👍: **{up}**\n👎: **{down}**\nApproval: **{approval}%**"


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
