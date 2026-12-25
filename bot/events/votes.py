import linkd
import stoat

from bot.services.votes import VoteService


@linkd.inject
async def handle_vote(
    event: stoat.MessageReactEvent, votes: VoteService = linkd.INJECTED
) -> None:
    await votes.handle_vote(event.message_id, event.user_id, event.emoji)
