SENT_TITLE = "Suggestion Resolved"
NOT_FOUND = (
    "I cannot find a suggestion with that ID to resolve. Use the suggestion ID from its "
    "card, such as `a1b2-c3d4`, or reply to the card."
)
SEVERAL_CARDS = "You replied to more than one suggestion. Please reply to only one."
DIFFERENT_CARD = (
    "You replied to one suggestion but gave the ID of another, so I don't know which you "
    "meant. Please use only one of them."
)
DELETED = "This suggestion's message was deleted, so it can't be resolved."
BEING_RESOLVED = (
    "This suggestion is already being resolved. If nothing changes, try again in two "
    "minutes."
)
REFUSED = (
    "Stoat didn't let me publish the result, so the suggestion is still pending. "
    "Please ask a server manager to check my channels and permissions with `config`."
)
FAILED = (
    "Stoat didn't respond properly, so the suggestion is still pending. "
    "Please try again in a moment."
)
LOST_RESULT_CHANNEL = (
    "I can't find the channel this should be moved to, so the suggestion is still "
    "pending. Please ask a server manager to check it with `config`."
)


def describe_already(state: str) -> str:
    return f"This suggestion has already been {state}."


def describe_untidy(state: str) -> str:
    return (
        f"The suggestion was {state}, but I couldn't tidy up its original message. "
        "Check that I have the **Manage Messages** permission there, then run the "
        "command again."
    )


def describe_resolved(suggestion_id: str, state: str, link: str) -> str:
    return (
        f"Thank you for resolving the `{suggestion_id}` suggestion. "
        f"It has been {state}.\n\n{link}"
    )


def describe_finished(suggestion_id: str, state: str, link: str) -> str:
    return (
        f"The `{suggestion_id}` suggestion had already been {state}, so I kept that "
        f"decision and finished tidying up.\n\n{link}"
    )
