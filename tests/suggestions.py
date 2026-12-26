"""A stand-in for Stoat's messages and reactions, and helpers to look at the results."""

import asyncio
from collections import defaultdict
from types import SimpleNamespace

from sqlalchemy import update
from sqlmodel import select

from bot.database import create_session
from bot.models import Suggestion
from bot.platform.errors import MissingError
from tests.servers import IDEAS


class FakePlatform:
    """Keeps cards and reactions in the same way Stoat does."""

    def __init__(self):
        self.cards = {}
        self.posted = 0
        self.reactions = defaultdict(set)
        self.error = None
        self.errors = {}
        self.dms = []
        self.is_channel_gone = True
        self.servers = set()
        self.crash_before = None
        self.crash_after = None

    async def call(self, name, action):
        await asyncio.sleep(0)
        if self.crash_before == name:
            raise Crash

        error = self.errors.get(name, self.error)
        if error is not None:
            raise error

        result = action()
        if self.crash_after == name:
            raise Crash

        return result

    def get_card(self, channel_id, message_id):
        card = self.cards.get(message_id)
        if card is None or card.channel_id != channel_id:
            raise MissingError

        return card

    async def post_card(self, channel_id, card, *, vote_emoji=()):
        def post():
            self.posted += 1
            message_id = f"CARD {self.posted}"
            self.cards[message_id] = SimpleNamespace(
                channel_id=channel_id,
                title=card.title,
                text=card.description,
                colour=card.colour,
                emoji=vote_emoji,
            )
            return message_id

        return await self.call("post_card", post)

    async def edit_card(self, channel_id, message_id, card):
        def edit():
            shown = self.get_card(channel_id, message_id)
            shown.text, shown.colour = card.description, card.colour

        await self.call("edit_card", edit)

    async def delete_card(self, channel_id, message_id):
        def delete():
            self.get_card(channel_id, message_id)
            del self.cards[message_id]

        await self.call("delete_card", delete)

    async def send_dm(self, user_id, card):
        await self.call("send_dm", lambda: self.dms.append((user_id, card)))

    async def is_channel_deleted(self, channel_id):
        return await self.call("is_channel_deleted", lambda: self.is_channel_gone)

    async def is_in_server(self, server_id):
        return await self.call("is_in_server", lambda: server_id in self.servers)

    async def count_votes(self, channel_id, message_id, emoji):
        def count():
            self.get_card(channel_id, message_id)
            return [len(self.reactions[message_id, each]) for each in emoji]

        return await self.call("count_votes", count)

    async def clear_votes(self, channel_id, message_id):
        def clear():
            self.get_card(channel_id, message_id)
            for key in [key for key in self.reactions if key[0] == message_id]:
                del self.reactions[key]

        await self.call("clear_votes", clear)

    async def remove_vote(self, channel_id, message_id, user_id, emoji):
        def remove():
            voters = self.reactions[message_id, emoji]
            if user_id not in voters:
                raise MissingError

            voters.remove(user_id)

        await self.call("remove_vote", remove)


class Crash(Exception):
    """The bot stopped here."""


async def get_rows(bot):
    async with create_session(bot.engine) as session:
        return (await session.exec(select(Suggestion))).all()


async def get_row(bot):
    (row,) = await get_rows(bot)
    return row


async def change_rows(bot, **values):
    async with create_session(bot.engine) as session:
        await session.exec(update(Suggestion).values(**values))
        await session.commit()


async def vote(bot, platform, user_id, emoji, message_id="CARD 1"):
    platform.reactions[message_id, emoji].add(user_id)
    event = SimpleNamespace(
        channel_id=IDEAS, message_id=message_id, user_id=user_id, emoji=emoji
    )
    await asyncio.create_task(bot.on_message_react(event))
