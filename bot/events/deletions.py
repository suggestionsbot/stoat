from collections.abc import Sequence

import linkd
import stoat

from bot.services.deletions import DeletionService


@linkd.inject
async def handle_deleted_messages(
    message_ids: Sequence[str], deletions: DeletionService = linkd.INJECTED
) -> None:
    await deletions.handle_messages(message_ids)


@linkd.inject
async def handle_lost_channel(
    event: stoat.ChannelDeleteEvent, deletions: DeletionService = linkd.INJECTED
) -> None:
    await deletions.handle_lost_channel(event.channel_id)
