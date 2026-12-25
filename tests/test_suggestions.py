import asyncio
import logging
from collections import defaultdict
from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import func, update
from sqlmodel import select

from bot import container
from bot.cache.config import CachedConfig
from bot.commands.permissions import Permission
from bot.database import create_session
from bot.models import Suggestion, SuggestionState
from bot.platform.errors import ForbiddenError, MissingError, PlatformError
from bot.services import suggestions as suggestion_service
from bot.services.votes import DOWN, UP, VOTE_EMOJI
from bot.text import errors as error_text
from bot.text import suggestions as suggestion_text
from tests.servers import (
    ALL_NEEDED,
    IDEAS,
    SERVER,
    add_member,
    add_server,
    create_role,
    run,
)


class FakePlatform:
    """Keeps reactions in the same way Stoat does."""

    def __init__(self):
        self.cards = []
        self.reactions = defaultdict(set)
        self.error = None

    async def post_card(self, channel_id, title, description, *, colour, vote_emoji):
        await asyncio.sleep(0)
        if self.error is not None:
            raise self.error

        card = SimpleNamespace(
            channel_id=channel_id, title=title, text=description, emoji=vote_emoji
        )
        self.cards.append(card)
        return f"CARD {len(self.cards)}"

    async def remove_vote(self, channel_id, message_id, user_id, emoji):
        if self.error is not None:
            raise self.error

        voters = self.reactions[message_id, emoji]
        if user_id not in voters:
            raise MissingError

        voters.remove(user_id)


@pytest.fixture
def platform(monkeypatch):
    platform = FakePlatform()
    monkeypatch.setattr(container, "Platform", lambda http: platform)
    return platform


@pytest.fixture
async def member(bot, server, platform):
    await bot.cache.set(SERVER, CachedConfig(suggestions_channel_id=IDEAS))
    return add_member(bot, "MEMBER", [])


async def get_rows(bot):
    async with create_session(bot.engine) as session:
        return (await session.exec(select(Suggestion))).all()


async def change_rows(bot, **values):
    async with create_session(bot.engine) as session:
        await session.exec(update(Suggestion).values(**values))
        await session.commit()


async def vote(bot, platform, user_id, emoji, message_id="CARD 1"):
    platform.reactions[message_id, emoji].add(user_id)
    event = SimpleNamespace(message_id=message_id, user_id=user_id, emoji=emoji)
    await asyncio.create_task(bot.on_message_react(event))


async def test_suggesting_posts_a_card_and_links_to_it(bot, member, platform, caplog):
    caplog.set_level(logging.DEBUG, "bot")

    message = await run(bot, member, "s!suggest More **frogs**\nplease")

    (row,) = await get_rows(bot)
    (card,) = platform.cards
    assert (card.channel_id, card.emoji) == (IDEAS, VOTE_EMOJI)
    assert card.title == f"Suggestion ID: {row.sID}"
    assert card.text.startswith("**Submitter**\nSam (<@MEMBER>)\n\n**Status**\nPending")
    assert card.text.endswith("**Suggestion**\nMore **frogs**\nplease")
    assert (row.server_id, row.author_id, row.author_name) == (SERVER, "MEMBER", "Sam")
    assert (row.state, row.message_id) == (SuggestionState.PENDING, "CARD 1")
    link = f"https://stoat.chat/server/{SERVER}/channel/{IDEAS}/CARD 1"
    assert message.reply == suggestion_text.describe_sent(IDEAS, link)
    message.delete.assert_awaited_once()
    assert f"Sam (MEMBER) suggested {row.sID} in {SERVER}" in caplog.text
    assert "frogs" not in caplog.text


async def test_the_card_is_the_only_reply_in_the_suggestions_channel(
    bot, member, platform
):
    message = await run(bot, member, "s!suggest Frogs", channel_id=IDEAS)

    assert len(platform.cards) == 1
    assert message.reply is None
    message.delete.assert_awaited_once()


async def test_suggesting_needs_a_channel(bot, member, platform):
    await bot.cache.set(SERVER, CachedConfig())
    message = await run(bot, member, "s!suggest Frogs")
    assert message.reply == suggestion_text.NO_CHANNEL

    await bot.cache.set(SERVER, CachedConfig(suggestions_channel_id="GONE"))
    message = await run(bot, member, "s!suggest Frogs")
    assert message.reply == suggestion_text.LOST_CHANNEL
    message.delete.assert_not_awaited()
    assert await get_rows(bot) == []


@pytest.mark.parametrize(
    ("lost", "is_refused"),
    [(Permission.REACT, True), (Permission.BYPASS_SLOWMODE, False)],
)
async def test_missing_permissions_are_named_before_anything_is_saved(
    bot, member, platform, lost, is_refused
):
    add_server(bot, roles={"BOTS": create_role(2, allow=ALL_NEEDED & ~lost)})

    message = await run(bot, member, "s!suggest Frogs")

    names = [str(lost.name)]
    refusal = error_text.describe_needed_permissions(IDEAS, names)
    assert (message.reply == refusal) is is_refused
    assert (platform.cards == []) is is_refused
    assert (await get_rows(bot) == []) is is_refused


async def test_images_and_long_suggestions_are_refused(bot, member, platform):
    message = await run(bot, member, "s!suggest Frogs", images=[object()])
    assert message.reply == suggestion_text.NO_IMAGES

    message = await run(bot, member, "s!suggest " + "é" * 501)
    assert message.reply == suggestion_text.describe_too_long(2)

    # The space added to a link counts
    message = await run(bot, member, "s!suggest [a](b)" + "x" * 995)
    assert message.reply == suggestion_text.describe_too_long(2)
    assert await get_rows(bot) == []

    await run(bot, member, "s!suggest " + "é" * 500)
    assert len(platform.cards) == 1


async def test_people_can_suggest_once_a_minute_in_each_server(bot, member, platform):
    await run(bot, member, "s!suggest First")

    message = await run(bot, member, "s!suggest Second")
    assert "Ahh man so fast! You must wait" in message.reply
    message.delete.assert_not_awaited()

    await run(bot, add_member(bot, "OTHER", []), "s!suggest Someone else")
    other_server = add_server(bot, server_id="T".ljust(26, "0"))
    await bot.cache.set(other_server.id, CachedConfig(suggestions_channel_id=IDEAS))
    await run(bot, member, "s!suggest Elsewhere", server=other_server)
    assert len(platform.cards) == 3

    await change_rows(bot, created_at=func.now() - timedelta(seconds=61))
    await run(bot, member, "s!suggest Second")
    assert len(platform.cards) == 4


async def test_sending_two_at_once_does_not_beat_the_cooldown(bot, member, platform):
    await asyncio.gather(*(run(bot, member, "s!suggest Frogs") for _ in range(5)))

    assert len(platform.cards) == 1


@pytest.mark.parametrize(
    ("error", "reply"),
    [
        (MissingError(), suggestion_text.LOST_CHANNEL),
        (ForbiddenError(), suggestion_text.CANNOT_POST),
        (PlatformError(), suggestion_text.STOAT_FAILED),
    ],
)
async def test_a_card_that_fails_to_post_leaves_nothing_behind(
    bot, member, platform, error, reply
):
    platform.error = error
    message = await run(bot, member, "s!suggest Frogs")

    assert message.reply == reply
    assert await get_rows(bot) == []

    # It didn't count towards the cooldown
    platform.error = None
    await run(bot, member, "s!suggest Frogs")
    assert len(platform.cards) == 1


async def test_a_taken_suggestion_id_is_not_used_again(
    bot, member, platform, monkeypatch
):
    ids = iter(["a1b2-c3d4", "a1b2-c3d4", "e5f6-g7h8"])
    monkeypatch.setattr(suggestion_service, "generate_id", lambda: next(ids))

    await run(bot, member, "s!suggest First")
    await run(bot, add_member(bot, "OTHER", []), "s!suggest Second")

    assert {row.sID for row in await get_rows(bot)} == {"a1b2-c3d4", "e5f6-g7h8"}


async def test_voting_the_other_way_replaces_the_first_vote(bot, member, platform):
    await run(bot, member, "s!suggest Frogs")

    await vote(bot, platform, "FAN", UP)
    await vote(bot, platform, "VOTER", UP)
    await vote(bot, platform, "VOTER", DOWN)
    assert platform.reactions["CARD 1", UP] == {"FAN"}
    assert platform.reactions["CARD 1", DOWN] == {"VOTER"}

    await vote(bot, platform, "VOTER", UP)
    assert platform.reactions["CARD 1", UP] == {"FAN", "VOTER"}
    assert platform.reactions["CARD 1", DOWN] == set()


async def test_votes_on_a_resolved_suggestion_are_undone(bot, member, platform):
    await run(bot, member, "s!suggest Frogs")
    await vote(bot, platform, "VOTER", UP)
    await change_rows(bot, state=SuggestionState.APPROVED)

    await vote(bot, platform, "VOTER", DOWN)

    assert platform.reactions["CARD 1", UP] == {"VOTER"}
    assert platform.reactions["CARD 1", DOWN] == set()


async def test_reactions_on_other_messages_are_left_alone(bot, member, platform):
    for emoji in (UP, DOWN):
        await vote(bot, platform, "VOTER", emoji, message_id="CHAT")

    assert platform.reactions["CHAT", UP] == platform.reactions["CHAT", DOWN] == {"VOTER"}


async def test_the_database_is_only_asked_about_votes_by_people(
    bot, member, platform, monkeypatch
):
    monkeypatch.setattr(bot, "manager", None)

    await vote(bot, platform, "VOTER", "🐸")
    await vote(bot, platform, "BOT", UP)


async def test_a_vote_that_cannot_be_removed_is_only_logged(
    bot, member, platform, caplog
):
    caplog.set_level(logging.DEBUG, "bot")
    await run(bot, member, "s!suggest Frogs")
    platform.error = ForbiddenError("MissingPermission")

    await vote(bot, platform, "VOTER", UP)

    assert "Couldn't remove a vote on message CARD 1: MissingPermission" in caplog.text


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("[safe](https://bad.example)", "[safe] (https://bad.example)"),
        ("[a [b](c)](d)", "[a [b] (c)] (d)"),
        (
            "[safe]\n\n[safe]: https://bad.example",
            "[safe]\n\n[safe] : https://bad.example",
        ),
        ("https://fine.example", "https://fine.example"),
    ],
)
def test_links_always_show_their_address(text, shown):
    assert suggestion_text.show_link_addresses(text) == shown


def test_names_cannot_format_the_card_and_are_shortened():
    assert suggestion_text.escape_name("**Sam**\n[x](y)") == (r"\*\*Sam\*\* \[x\]\(y\)")
    # Never cut between a backslash and what it escapes
    assert suggestion_text.escape_name("a" + "*" * 40) == "a" + r"\*" * 19
    assert suggestion_text.escape_name("é" * 40) == "é" * 20
