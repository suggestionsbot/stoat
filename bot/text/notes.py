SAVED_TITLE = "Suggestion Note Updated"
NO_TEXT = "Please write the note too, such as `note a1b2-c3d4 Planned for next month`."
CARD_NOT_UPDATED = (
    "The note was saved, but I couldn't update the suggestion's message. Check that it "
    "still exists and that I have the **Send Messages**, **Send Embeds** and **Use "
    "External Emojis** permissions there, then run the command again."
)


def describe_saved(link: str) -> str:
    return f"Your change has been made to the suggestion.\n\n{link}"
