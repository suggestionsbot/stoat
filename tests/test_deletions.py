import asyncio
from types import SimpleNamespace

import pytest
from sqlalchemy import func

from bot.models import SuggestionState
from bot.platform.errors import PlatformError
from bot.services import deletions
from tests.servers import IDEAS, RESULTS, run
from tests.suggestions import change_rows, get_row


@pytest.fixture(autouse=True)
def no_delay(monkeypatch):
    monkeypatch.setattr(deletions, "CHANNEL_DELETE_DELAY", 0)


async def delete_message(bot, message_id):
    event = SimpleNamespace(channel_id=IDEAS, message_id=message_id)
    await asyncio.create_task(bot.on_message_delete(event))


async def delete_messages(bot, message_id):
    event = SimpleNamespace(channel_id=IDEAS, message_ids=["CHAT", message_id])
    await asyncio.create_task(bot.on_message_delete_bulk(event))


async def lose_channel(bot, channel_id=IDEAS):
    event = SimpleNamespace(channel_id=channel_id)
    await asyncio.create_task(bot.on_channel_delete(event))


@pytest.mark.parametrize("delete", [delete_message, delete_messages])
async def test_deleting_a_card_deletes_the_suggestion(bot, staff, platform, delete):
    await delete(bot, "OTHER")
    assert (await get_row(bot)).state == SuggestionState.PENDING

    await delete(bot, "CARD 1")

    row = await get_row(bot)
    assert row.state == SuggestionState.DELETED
    assert row.deleted_at is not None
    assert platform.dms == []


async def test_resolved_and_claimed_suggestions_are_left_alone(bot, staff, platform):
    await change_rows(bot, claimed_at=func.now())
    await delete_message(bot, "CARD 1")
    await lose_channel(bot)
    assert (await get_row(bot)).state == SuggestionState.PENDING

    await change_rows(bot, claimed_at=None)
    await run(bot, staff, "s!approve", replies=["CARD 1"])
    await delete_message(bot, "CARD 1")
    await lose_channel(bot)
    assert (await get_row(bot)).state == SuggestionState.APPROVED


async def test_deleting_the_channel_deletes_its_suggestions(bot, staff, platform):
    await lose_channel(bot, RESULTS)
    assert (await get_row(bot)).state == SuggestionState.PENDING

    await lose_channel(bot)
    assert (await get_row(bot)).state == SuggestionState.DELETED


async def test_losing_access_to_a_channel_deletes_nothing(bot, staff, platform):
    platform.is_channel_gone = False
    await lose_channel(bot)

    platform.errors["is_channel_deleted"] = PlatformError()
    await lose_channel(bot)

    assert (await get_row(bot)).state == SuggestionState.PENDING
