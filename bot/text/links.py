DOCS = "https://stoat.suggestions.gg"
SOURCE_CODE = "https://github.com/suggestionsbot/stoat"
ISSUES = f"{SOURCE_CODE}/issues"
DISCUSSIONS = f"{SOURCE_CODE}/discussions"


def create_message_link(
    app_url: str, server_id: str, channel_id: str, message_id: str
) -> str:
    return f"{app_url}/server/{server_id}/channel/{channel_id}/{message_id}"
