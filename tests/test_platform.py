import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import stoat

from bot.platform import messages
from bot.platform.errors import ForbiddenError, MissingError, PlatformError
from bot.platform.messages import Card, Platform


def create_error(error_type, status):
    response = SimpleNamespace(status=status, reason="")
    return error_type(response, {"type": "Refused"})


def create_platform(**methods):
    return Platform(SimpleNamespace(**methods))  # ty: ignore[invalid-argument-type]


def create_proxy_error():
    """A 404 page from something in front of Stoat, such as while it restarts."""
    return stoat.NotFound(SimpleNamespace(status=404, reason=""), "404 page not found")  # ty: ignore[invalid-argument-type]


async def post(send_message):
    return await create_platform(send_message=send_message).post_card(
        "CHANNEL", Card("Title", "Hi <@USER>", "#FFD663"), vote_emoji=("👍", "👎")
    )


async def test_cards_only_put_text_in_the_embed_where_it_cannot_ping():
    send_message = AsyncMock(return_value=SimpleNamespace(id="MESSAGE"))

    assert await post(send_message) == "MESSAGE"

    call = send_message.await_args
    assert call is not None
    assert call.args == ("CHANNEL",)
    assert call.kwargs.keys() == {"embeds", "interactions"}
    assert call.kwargs["embeds"][0].description == "Hi <@USER>"
    assert call.kwargs["interactions"].to_dict() == {
        "reactions": ["👍", "👎"],
        "restrict_reactions": True,
    }


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (create_error(stoat.NotFound, 404), MissingError),
        (create_proxy_error(), PlatformError),
        (create_error(stoat.Forbidden, 403), ForbiddenError),
        (create_error(stoat.InternalServerError, 500), PlatformError),
        (ConnectionResetError(), PlatformError),
    ],
)
async def test_stoat_errors_become_ours(error, expected):
    remove = AsyncMock(side_effect=error)
    platform = create_platform(remove_reactions_from_message=remove)

    with pytest.raises(PlatformError) as raised:
        await platform.remove_vote("CHANNEL", "MESSAGE", "USER", "👍")

    assert type(raised.value) is expected


async def test_posting_gives_up_when_stoat_is_too_slow(monkeypatch):
    monkeypatch.setattr(messages, "REQUEST_TIMEOUT", 0.01)

    async def never_answer(*args, **kwargs):
        await asyncio.Event().wait()

    with pytest.raises(PlatformError):
        await post(never_answer)


async def test_votes_are_counted_without_the_bots_own():
    reactions = {"👍": ("BOT", "A", "B"), "👎": ("A",)}
    message = SimpleNamespace(author_id="BOT", reactions=reactions)
    platform = create_platform(get_message=AsyncMock(return_value=message))

    assert await platform.count_votes("CHANNEL", "MESSAGE", ("👍", "👎", "🐸")) == [
        2,
        1,
        0,
    ]


@pytest.mark.parametrize(
    ("answer", "is_deleted"),
    [
        ({"return_value": SimpleNamespace()}, False),
        ({"side_effect": create_error(stoat.Forbidden, 403)}, False),
        ({"side_effect": create_error(stoat.NotFound, 404)}, True),
    ],
)
async def test_only_a_channel_that_is_not_found_is_deleted(answer, is_deleted):
    platform = create_platform(get_channel=AsyncMock(**answer))

    assert await platform.is_channel_deleted("CHANNEL") is is_deleted


async def test_dms_go_to_the_persons_own_channel():
    send_message = AsyncMock()
    open_dm = AsyncMock(return_value=SimpleNamespace(id="DM"))
    platform = create_platform(open_dm=open_dm, send_message=send_message)

    await platform.send_dm("USER", Card("Title", "Hi <@USER>", "#FFD663"))

    open_dm.assert_awaited_once_with("USER")
    call = send_message.await_args
    assert call is not None
    assert call.args == ("DM",)
    assert call.kwargs.keys() == {"embeds"}


async def test_only_not_found_means_the_bot_left_a_server():
    get_server = AsyncMock()
    platform = create_platform(get_server=get_server)
    assert await platform.is_in_server("SERVER") is True

    get_server.side_effect = create_error(stoat.NotFound, 404)
    assert await platform.is_in_server("SERVER") is False

    get_server.side_effect = create_error(stoat.Forbidden, 403)
    with pytest.raises(PlatformError):
        await platform.is_in_server("SERVER")
