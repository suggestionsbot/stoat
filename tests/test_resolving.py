import asyncio
import logging
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func

from bot.cache.config import CachedConfig
from bot.commands.permissions import Permission
from bot.models import Suggestion, SuggestionState
from bot.platform.errors import ForbiddenError, MissingError, PlatformError
from bot.services.suggestions import create_card
from bot.services.votes import UP
from bot.text import errors as error_text
from bot.text import links
from bot.text import resolving as resolving_text
from bot.text import suggestions as suggestion_text
from bot.text.dms import describe_decision, describe_dm
from tests.servers import (
    ALL_NEEDED,
    IDEAS,
    MANAGE_SERVER,
    RESULTS,
    SERVER,
    add_member,
    add_server,
    create_channel,
    create_role,
    override,
    run,
)
from tests.suggestions import change_rows, get_row, get_rows, vote

LINK = f"https://stoat.chat/server/{SERVER}/channel"


async def move_results(bot, **channels):
    config = CachedConfig(suggestions_channel_id=IDEAS, **channels)
    await bot.cache.set(SERVER, config)


async def test_approving_edits_the_card_in_place(bot, staff, platform, caplog):
    caplog.set_level(logging.DEBUG, "bot")
    sid = (await get_row(bot)).sID

    message = await run(bot, staff, f"s!approve {sid.upper()} Good [idea](x)")

    row = await get_row(bot)
    assert (row.state, row.up_votes, row.down_votes) == (SuggestionState.APPROVED, 2, 1)
    assert (row.resolved_by_id, row.reason) == ("STAFF", "Good [idea](x)")
    assert row.finished_at is not None
    (card,) = platform.cards.values()
    assert "**Status**\nApproved" in card.text
    assert "**Resolved By**\nSam (<@STAFF>)" in card.text
    assert "👍: **2**\n👎: **1**\nApproval: **67%**" in card.text
    assert card.text.endswith(
        "**Resolution Note**\nGood [idea] (x)\n\n**Suggestion**\nFrogs"
    )
    assert card.colour == "#00E640"
    assert platform.reactions == {}
    link = f"{LINK}/{IDEAS}/CARD 1"
    assert message.reply == resolving_text.describe_resolved(sid, "approved", link)
    message.delete.assert_awaited_once()
    assert f"Sam (STAFF) chose approved for {sid}" in caplog.text
    assert "idea" not in caplog.text


async def test_rejecting_can_move_the_card(bot, staff, platform):
    await move_results(bot, rejected_channel_id=RESULTS)
    sid = (await get_row(bot)).sID

    message = await run(bot, staff, f"s!reject {sid}")

    row = await get_row(bot)
    assert (row.state, row.reason) == (SuggestionState.REJECTED, None)
    assert (row.result_channel_id, row.result_message_id) == (RESULTS, "CARD 2")
    assert platform.cards.keys() == {"CARD 2"}
    card = platform.cards["CARD 2"]
    assert (card.channel_id, card.emoji, card.colour) == (RESULTS, (), "#CF000F")
    assert "Resolution Note" not in card.text
    assert f"{LINK}/{RESULTS}/CARD 2" in message.reply


async def test_moving_a_card_does_not_need_to_read_the_result_channel(
    bot, staff, platform
):
    closed = {"BOTS": override(deny=Permission.READ_MESSAGE_HISTORY)}
    results = create_channel(RESULTS, "results", role_permissions=closed)
    add_server(bot, channels=[create_channel(IDEAS, "ideas"), results])
    await move_results(bot, approved_channel_id=RESULTS)

    await run(bot, staff, "s!approve", replies=["CARD 1"])

    assert (await get_row(bot)).state == SuggestionState.APPROVED


@pytest.mark.parametrize("command", ["approve", "reject"])
async def test_only_staff_can_resolve(bot, staff, member, platform, command):
    sid = (await get_row(bot)).sID

    message = await run(bot, member, f"s!{command} {sid}")

    assert message.reply == error_text.STAFF_ONLY
    assert (await get_row(bot)).state == SuggestionState.PENDING


async def test_replying_to_a_card_replaces_the_id(bot, staff, platform):
    message = await run(bot, staff, "s!approve long-term plan", replies=["CARD 1"])

    assert "approved" in message.reply
    assert (await get_row(bot)).reason == "long-term plan"


async def test_an_id_that_matches_the_reply_is_left_out_of_the_reason(
    bot, staff, platform
):
    sid = (await get_row(bot)).sID

    await run(bot, staff, f"s!approve {sid}\nPlan", replies=["CHAT", "CARD 1"])

    assert (await get_row(bot)).reason == "Plan"


async def test_unclear_replies_are_refused(bot, staff, platform):
    first = (await get_row(bot)).sID
    await run(bot, add_member(bot, "OTHER", []), "s!suggest Toads")

    message = await run(bot, staff, "s!approve", replies=["CARD 1", "CARD 2"])
    assert message.reply == resolving_text.SEVERAL_CARDS

    message = await run(bot, staff, f"s!approve {first}", replies=["CARD 2"])
    assert message.reply == resolving_text.DIFFERENT_CARD
    assert {row.state for row in await get_rows(bot)} == {SuggestionState.PENDING}


async def test_suggestions_in_other_servers_are_not_found(bot, staff, platform):
    sid = (await get_row(bot)).sID
    other = add_server(bot, server_id="T".ljust(26, "0"))

    for content, replies in (
        (f"s!approve {sid}", []),
        ("s!approve", ["CARD 1"]),
        ("s!approve", []),
    ):
        message = await run(bot, staff, content, server=other, replies=replies)
        assert message.reply == resolving_text.NOT_FOUND


async def test_long_reasons_are_refused(bot, staff, platform):
    message = await run(bot, staff, "s!approve " + "x" * 251, replies=["CARD 1"])

    assert message.reply == suggestion_text.describe_too_long("reason", 1)
    assert (await get_row(bot)).claimed_at is None


async def test_missing_permissions_are_found_before_anything_changes(
    bot, staff, platform
):
    add_server(
        bot,
        roles={
            "BOTS": create_role(2, allow=ALL_NEEDED & ~Permission.SEND_EMBEDS),
            "MANAGERS": create_role(1, allow=MANAGE_SERVER),
        },
    )

    message = await run(bot, staff, "s!approve", replies=["CARD 1"])

    names = ["SEND_EMBEDS"]
    assert message.reply == error_text.describe_needed_permissions(IDEAS, names)
    assert (await get_row(bot)).claimed_at is None

    await move_results(bot, approved_channel_id="GONE")
    message = await run(bot, staff, "s!approve", replies=["CARD 1"])
    assert "Send Embeds" not in message.reply
    assert message.reply == resolving_text.LOST_RESULT_CHANNEL


@pytest.mark.parametrize("is_moved", [False, True])
@pytest.mark.parametrize("when", ["crash_before", "crash_after"])
@pytest.mark.parametrize("step", ["count_votes", "publish", "tidy_up"])
async def test_resolving_can_stop_anywhere_and_run_again(
    bot, staff, platform, is_moved, when, step
):
    if is_moved:
        await move_results(bot, approved_channel_id=RESULTS, rejected_channel_id=RESULTS)

    calls = {
        "publish": "post_card" if is_moved else "edit_card",
        "tidy_up": "delete_card" if is_moved else "clear_votes",
    }
    setattr(platform, when, calls.get(step, step))
    message = await run(bot, staff, "s!approve First", replies=["CARD 1"])
    assert "Something went wrong" not in message.reply
    assert "reference" in message.reply
    setattr(platform, when, None)

    was_published = step == "tidy_up"
    row = await get_row(bot)
    if was_published:
        assert row.state == SuggestionState.APPROVED

    else:
        # The claim is still held, until it runs out
        message = await run(bot, staff, f"s!reject {row.sID}")
        assert message.reply == resolving_text.BEING_CHANGED
        assert row.state == SuggestionState.PENDING
        await change_rows(bot, claimed_at=func.now() - timedelta(seconds=121))

    message = await run(bot, staff, f"s!reject {row.sID} Second")

    row = await get_row(bot)
    expected = ("approved", "First") if was_published else ("rejected", "Second")
    assert (row.state, row.reason) == expected
    assert (row.up_votes, row.down_votes) == (2, 1)
    assert row.finished_at is not None
    assert ("finished tidying up" in message.reply) is was_published

    current = platform.cards[row.result_message_id or row.message_id]
    assert f"**Status**\n{expected[0].capitalize()}" in current.text
    assert platform.reactions == {} or is_moved
    # Only stopping between posting a card and saving its ID leaves a spare one
    is_spare_left = is_moved and (when, step) == ("crash_after", "publish")
    assert len(platform.cards) == 1 + is_spare_left

    message = await run(bot, staff, f"s!approve {row.sID}")
    assert message.reply == resolving_text.describe_already(row.state)
    assert len(platform.dms) == 1


@pytest.mark.parametrize(
    ("step", "error", "reply"),
    [
        ("count_votes", PlatformError(), resolving_text.FAILED),
        ("count_votes", ForbiddenError(), resolving_text.REFUSED),
        ("post_card", PlatformError(), resolving_text.FAILED),
        ("post_card", MissingError(), resolving_text.REFUSED),
    ],
)
async def test_failing_to_publish_leaves_it_pending_and_open(
    bot, staff, platform, step, error, reply
):
    await move_results(bot, approved_channel_id=RESULTS)
    platform.errors[step] = error

    message = await run(bot, staff, "s!approve First", replies=["CARD 1"])

    assert message.reply == reply
    message.delete.assert_not_awaited()
    row = await get_row(bot)
    assert (row.state, row.claimed_at) == (SuggestionState.PENDING, None)
    assert (row.reason, row.resolved_by_id, row.up_votes) == (None, None, None)

    # Votes made before the next try count, and the next decision wins
    platform.errors.clear()
    await vote(bot, platform, "D", UP)
    await run(bot, staff, "s!reject", replies=["CARD 1"])
    row = await get_row(bot)
    assert (row.state, row.up_votes) == (SuggestionState.REJECTED, 3)


async def test_failing_to_tidy_up_keeps_the_decision(bot, staff, platform):
    platform.errors["clear_votes"] = ForbiddenError()

    message = await run(bot, staff, "s!approve", replies=["CARD 1"])

    assert message.reply == resolving_text.describe_untidy("approved")
    row = await get_row(bot)
    assert (row.state, row.finished_at) == (SuggestionState.APPROVED, None)


async def test_two_staff_finishing_at_once_send_one_dm(bot, staff, platform):
    platform.errors["clear_votes"] = ForbiddenError()
    await run(bot, staff, "s!approve", replies=["CARD 1"])
    assert platform.dms == []

    platform.errors.clear()
    await asyncio.gather(
        *(run(bot, staff, "s!approve", replies=["CARD 1"]) for _ in range(4))
    )

    assert len(platform.dms) == 1


@pytest.mark.parametrize("step", ["count_votes", "edit_card"])
async def test_a_deleted_card_marks_the_suggestion_as_deleted(bot, staff, platform, step):
    platform.errors[step] = MissingError()

    for _ in range(2):
        message = await run(bot, staff, "s!approve", replies=["CARD 1"])
        assert message.reply == resolving_text.DELETED

    row = await get_row(bot)
    assert (row.state, row.claimed_at) == (SuggestionState.DELETED, None)
    assert row.deleted_at is not None


async def test_two_staff_at_once_only_publish_once(bot, staff, platform):
    await move_results(bot, approved_channel_id=RESULTS, rejected_channel_id=RESULTS)

    await asyncio.gather(
        *(
            run(bot, staff, f"s!{command}", replies=["CARD 1"])
            for command in ("approve", "reject", "approve", "reject")
        )
    )

    assert platform.posted == 2
    assert len(platform.cards) == 1
    assert len(platform.dms) == 1


def test_the_fullest_card_and_dm_fit():
    now = datetime.now(UTC)
    suggestion = Suggestion(
        sID="a1b2-c3d4",
        server_id=SERVER,
        author_id=IDEAS,
        author_name="*" * 40,
        text="x" * suggestion_text.MAX_SUGGESTION_BYTES,
        channel_id=IDEAS,
        state=SuggestionState.APPROVED,
        reason="x" * suggestion_text.MAX_REASON_BYTES,
        resolved_by_id=IDEAS,
        resolved_by_name="*" * 40,
        note="x" * suggestion_text.MAX_NOTE_BYTES,
        note_by_id=IDEAS,
        note_by_name="*" * 40,
        up_votes=1_000_000,
        down_votes=1_000_000,
        created_at=now,
        claimed_at=now,
    )

    link = links.create_card_link("https://a-long-address.example.com", suggestion)
    dm = describe_dm(suggestion, describe_decision(suggestion), link)
    assert len(create_card(suggestion).description.encode()) <= 2000
    assert len(dm.encode()) <= 2000


def test_a_card_without_votes_says_so():
    assert suggestion_text.describe_results(0, 0) == "No votes"


async def test_the_author_is_told_without_naming_staff(bot, staff, platform):
    await move_results(bot, approved_channel_id=RESULTS)
    await run(bot, staff, "s!note Soon", replies=["CARD 1"])
    platform.dms.clear()

    await run(bot, staff, "s!approve Good [idea](x)", replies=["CARD 1"])

    sid = (await get_row(bot)).sID
    ((user_id, dm),) = platform.dms
    assert (user_id, dm.title, dm.colour) == ("MEMBER", "Suggestion Approved", "#00E640")
    assert dm.description == (
        f"Your suggestion `{sid}` has been approved.\n\n{LINK}/{RESULTS}/CARD 2\n\n"
        "**Results**\n👍: **2**\n👎: **1**\nApproval: **67%**\n\n"
        "**Resolution Note**\nGood [idea] (x)\n\n**Moderator Note**\nSoon\n\n"
        "**Suggestion**\nFrogs"
    )


@pytest.mark.parametrize("command", ["approve", "note"])
async def test_a_dm_that_fails_changes_nothing_else(
    bot, staff, platform, caplog, command
):
    caplog.set_level(logging.DEBUG, "bot")
    platform.errors["send_dm"] = ForbiddenError()

    message = await run(bot, staff, f"s!{command} Lovely", replies=["CARD 1"])

    message.delete.assert_awaited_once()
    assert "Couldn't DM the author" in caplog.text
    assert "Lovely" not in caplog.text
