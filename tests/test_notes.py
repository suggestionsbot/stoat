import asyncio
import logging

import pytest

from bot.models import SuggestionState
from bot.platform.errors import MissingError, PlatformError
from bot.services.suggestions import SuggestionService
from bot.text import errors as error_text
from bot.text import notes as note_text
from bot.text import resolving as resolving_text
from bot.text import suggestions as suggestion_text
from tests.servers import IDEAS, SERVER, add_member, run
from tests.suggestions import change_rows, get_row

LINK = f"https://stoat.chat/server/{SERVER}/channel/{IDEAS}/CARD 1"


async def test_adding_a_note_updates_the_card_and_tells_the_author(
    bot, staff, platform, caplog
):
    caplog.set_level(logging.DEBUG, "bot")
    sid = (await get_row(bot)).sID

    message = await run(bot, staff, f"s!note {sid} Next [month](x)")

    row = await get_row(bot)
    assert (row.note, row.note_by_id, row.note_by_name) == (
        "Next [month](x)",
        "STAFF",
        "Sam",
    )
    assert row.note_at is not None
    assert (row.state, row.claimed_at) == (SuggestionState.PENDING, None)
    card = platform.cards["CARD 1"]
    assert "**Status**\nPending" in card.text
    assert card.text.endswith(
        "**Moderator**\nSam (<@STAFF>)\n\n**Moderator Note**\nNext [month] (x)\n\n"
        "**Suggestion**\nFrogs"
    )
    ((user_id, dm),) = platform.dms
    assert (user_id, dm.title) == ("MEMBER", note_text.SAVED_TITLE)
    assert dm.description == (
        f"A moderator has changed the note on your suggestion `{sid}`.\n\n{LINK}\n\n"
        "**Moderator Note**\nNext [month] (x)\n\n**Suggestion**\nFrogs"
    )
    assert message.reply == note_text.describe_saved(LINK)
    message.delete.assert_awaited_once()
    assert f"Sam (STAFF) set the note on {sid}" in caplog.text
    assert "month" not in caplog.text


async def test_a_note_can_be_removed(bot, staff, platform):
    await run(bot, staff, "s!note Soon", replies=["CARD 1"])

    await run(bot, staff, "s!removenote", replies=["CARD 1"])

    row = await get_row(bot)
    assert (row.note, row.note_by_id, row.note_by_name) == (None, None, None)
    assert row.note_at is None
    assert "Moderator" not in platform.cards["CARD 1"].text
    assert "A moderator has removed the note" in platform.dms[1][1].description


async def test_the_same_note_keeps_its_writer_and_time(bot, staff, platform):
    await run(bot, staff, "s!note Soon", replies=["CARD 1"])
    before = await get_row(bot)

    await run(bot, add_member(bot, "OTHER", ["BOTS"]), "s!note Soon", replies=["CARD 1"])

    row = await get_row(bot)
    assert (row.note_by_id, row.note_at) == ("STAFF", before.note_at)
    assert len(platform.dms) == 1


async def test_a_new_note_gets_a_new_time(bot, staff, platform):
    await run(bot, staff, "s!note Soon", replies=["CARD 1"])
    before = await get_row(bot)

    await run(bot, staff, "s!note Later", replies=["CARD 1"])

    assert (await get_row(bot)).note_at > before.note_at


async def test_a_resolved_suggestion_keeps_its_result(bot, staff, platform):
    await run(bot, staff, "s!approve", replies=["CARD 1"])
    before = await get_row(bot)

    await run(bot, staff, "s!note Done", replies=["CARD 1"])

    row = await get_row(bot)
    assert (row.state, row.claimed_at) == (SuggestionState.APPROVED, before.claimed_at)
    assert "**Status**\nApproved" in platform.cards["CARD 1"].text
    assert "**Moderator Note**\nDone" in platform.cards["CARD 1"].text


@pytest.mark.parametrize("command", ["note", "removenote"])
async def test_only_staff_can_change_notes(bot, staff, member, platform, command):
    message = await run(bot, member, f"s!{command} Hi", replies=["CARD 1"])

    assert message.reply == error_text.STAFF_ONLY
    assert (await get_row(bot)).note is None


async def test_empty_and_long_notes_are_refused(bot, staff, platform):
    sid = (await get_row(bot)).sID
    message = await run(bot, staff, f"s!note {sid}")
    assert message.reply == note_text.NO_TEXT

    message = await run(bot, staff, f"s!note {sid} {'x' * 251}")
    assert message.reply == suggestion_text.describe_too_long("note", 1)
    assert (await get_row(bot)).note is None


async def test_a_card_that_fails_to_update_can_be_tried_again(bot, staff, platform):
    platform.errors["edit_card"] = PlatformError()

    message = await run(bot, staff, "s!note Soon", replies=["CARD 1"])

    assert message.reply == note_text.CARD_NOT_UPDATED
    row = await get_row(bot)
    assert (row.note, row.claimed_at) == ("Soon", None)

    platform.errors.clear()
    await run(bot, staff, "s!note Soon", replies=["CARD 1"])
    assert "Soon" in platform.cards["CARD 1"].text
    assert len(platform.dms) == 1


@pytest.mark.parametrize("is_resolved", [False, True])
async def test_a_missing_card_only_deletes_a_pending_suggestion(
    bot, staff, platform, is_resolved
):
    if is_resolved:
        await run(bot, staff, "s!approve", replies=["CARD 1"])

    platform.errors["edit_card"] = MissingError()

    message = await run(bot, staff, "s!note Soon", replies=["CARD 1"])

    state = (await get_row(bot)).state
    if is_resolved:
        assert state == SuggestionState.APPROVED
        assert message.reply == note_text.CARD_NOT_UPDATED

    else:
        assert state == SuggestionState.DELETED
        assert message.reply == resolving_text.DELETED


async def test_a_note_never_covers_a_result(bot, staff, platform):
    await asyncio.gather(
        *(
            run(bot, staff, f"s!{command}", replies=["CARD 1"])
            for command in ("approve", "note Soon", "approve", "note Later")
        )
    )

    row = await get_row(bot)
    status = f"**Status**\n{row.state.capitalize()}"
    assert status in platform.cards["CARD 1"].text


async def test_a_note_added_just_before_resolving_is_on_the_result(
    bot, staff, platform, monkeypatch
):
    find = SuggestionService.find

    async def find_then_add_note(self, *args):
        found = await find(self, *args)
        await change_rows(bot, note="Soon", note_by_id="STAFF", note_by_name="Sam")
        return found

    monkeypatch.setattr(SuggestionService, "find", find_then_add_note)

    await run(bot, staff, "s!approve", replies=["CARD 1"])

    text = platform.cards["CARD 1"].text
    assert "**Status**\nApproved" in text
    assert "**Moderator Note**\nSoon" in text
