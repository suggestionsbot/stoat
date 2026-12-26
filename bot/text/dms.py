from bot.models import Suggestion
from bot.text.suggestions import describe_results, join_parts, show_link_addresses

NOTE_TITLE = "Suggestion Note Updated"


def describe_decision_title(state: str) -> str:
    return f"Suggestion {state.capitalize()}"


def describe_decision(suggestion: Suggestion) -> str:
    return f"Your suggestion `{suggestion.sID}` has been {suggestion.state}."


def describe_note(suggestion: Suggestion) -> str:
    if suggestion.note is None:
        return f"A moderator has removed the note on your suggestion `{suggestion.sID}`."

    return f"A moderator has changed the note on your suggestion `{suggestion.sID}`."


def describe_dm(suggestion: Suggestion, what_happened: str, link: str) -> str:
    """Leave out who did it, as staff aren't named in DMs."""
    parts = []
    if suggestion.up_votes is not None and suggestion.down_votes is not None:
        results = describe_results(suggestion.up_votes, suggestion.down_votes)
        parts.append(("Results", results))

    # What people wrote goes last, as an unclosed code block would hide what's below it
    if suggestion.reason:
        parts.append(("Resolution Note", show_link_addresses(suggestion.reason)))

    if suggestion.note:
        parts.append(("Moderator Note", show_link_addresses(suggestion.note)))

    parts.append(("Suggestion", show_link_addresses(suggestion.text)))
    return f"{what_happened}\n\n{link}\n\n{join_parts(parts)}"
