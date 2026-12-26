from bot.models import Suggestion

DOCS = "https://stoat.suggestions.gg"
SOURCE_CODE = "https://github.com/suggestionsbot/stoat"
ISSUES = f"{SOURCE_CODE}/issues"
DISCUSSIONS = f"{SOURCE_CODE}/discussions"


def create_message_link(
    app_url: str, server_id: str, channel_id: str, message_id: str
) -> str:
    return f"{app_url}/server/{server_id}/channel/{channel_id}/{message_id}"


def create_card_link(app_url: str, suggestion: Suggestion) -> str:
    """Link to the result card if there is one, as the original gets deleted."""
    return create_message_link(
        app_url,
        suggestion.server_id,
        suggestion.result_channel_id or suggestion.channel_id,
        str(suggestion.result_message_id or suggestion.message_id),
    )
