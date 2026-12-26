import asyncio
import contextlib
import json

import linkd
import pytest
import stoat
from aiohttp import WSMsgType, web

from bot.client import SuggestionsBot
from bot.connection import HeartbeatAdapter, ReconnectingShard
from bot.container import create_manager
from bot.settings import load_settings

ANSWER = "answer"
CLOSE_DURING_LOGIN = "close during login"
ERROR_DURING_LOGIN = "error during login"
IGNORE_PINGS = "ignore pings"
GATEWAY_TIMEOUT = "gateway timeout"
REJECT_TOKEN = "reject token"


class FakeStoat:
    """A server that treats each new connection as the next behaviour says."""

    def __init__(self, behaviours):
        self.behaviours = behaviours
        self.connections = 0
        self.logged_in = asyncio.Event()

    async def handle(self, request):
        behaviour = self.behaviours[min(self.connections, len(self.behaviours) - 1)]
        self.connections += 1
        if behaviour == GATEWAY_TIMEOUT:
            return web.Response(status=504)

        socket = web.WebSocketResponse(autoping=behaviour != IGNORE_PINGS)
        await socket.prepare(request)
        async for frame in socket:
            if frame.type is WSMsgType.TEXT:
                assert json.loads(frame.data)["type"] == "Authenticate"
                await self.log_in(socket, behaviour)

        return socket

    async def log_in(self, socket, behaviour):
        errors = {
            ERROR_DURING_LOGIN: "InternalError",
            REJECT_TOKEN: "InvalidSession",
        }
        if behaviour == CLOSE_DURING_LOGIN:
            await socket.close()

        elif behaviour in errors:
            await socket.send_json({"type": "Error", "data": {"type": errors[behaviour]}})

        else:
            await socket.send_json({"type": "Authenticated"})
            if behaviour == ANSWER:
                self.logged_in.set()


@contextlib.asynccontextmanager
async def connect_to(behaviours):
    fake = FakeStoat(behaviours)
    app = web.Application()
    app.router.add_get("/", fake.handle)
    runner = web.AppRunner(app, shutdown_timeout=0.1)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = runner.addresses[0][1]

    adapter = HeartbeatAdapter()
    adapter.heartbeat = 0.1
    shard = ReconnectingShard(
        "token",
        adapter=adapter,
        base_url=f"http://127.0.0.1:{port}/",
        state=stoat.State(),
    )
    shard.retry_delay = 0.01
    connection = asyncio.create_task(shard.connect())
    try:
        yield fake, connection

    finally:
        connection.cancel()
        await asyncio.wait({connection})
        await shard.close()
        await shard.cleanup()
        await runner.cleanup()


@pytest.mark.parametrize(
    "problem",
    [CLOSE_DURING_LOGIN, ERROR_DURING_LOGIN, IGNORE_PINGS, GATEWAY_TIMEOUT],
)
async def test_reconnects_after(problem):
    async with connect_to([problem, ANSWER]) as (fake, connection):
        await asyncio.wait_for(fake.logged_in.wait(), timeout=8)

        assert fake.connections == 2
        assert not connection.done()


async def test_an_outage_is_retried_slowly():
    attempts = 0

    class RefusedAdapter(HeartbeatAdapter):
        async def websocket(self, url, **kwargs):
            nonlocal attempts
            attempts += 1
            raise ConnectionRefusedError(111, "refused")

    shard = ReconnectingShard("token", adapter=RefusedAdapter(), state=stoat.State())
    shard.retry_delay = 0.1
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(shard.connect(), timeout=0.35)

    assert 2 <= attempts <= 4


async def test_a_healthy_connection_is_kept():
    async with connect_to([ANSWER]) as (fake, _):
        await asyncio.sleep(1)

        assert fake.connections == 1


async def test_a_rejected_token_is_not_retried():
    async with connect_to([REJECT_TOKEN]) as (fake, connection):
        with pytest.raises(stoat.AuthenticationError):
            await asyncio.wait_for(asyncio.shield(connection), timeout=5)

        assert fake.connections == 1


@contextlib.asynccontextmanager
async def send_requests_to(handler):
    """Give the bot's own HTTP client a Stoat that answers with the handler."""
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", handler)
    runner = web.AppRunner(app, shutdown_timeout=0.1)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    settings = load_settings(
        {
            "STOAT_BOT_TOKEN": "token",
            "DATABASE_URL": "postgresql://localhost/unused",
            "STOAT_API_URL": f"http://127.0.0.1:{runner.addresses[0][1]}",
            "STOAT_WS_URL": "ws://127.0.0.1",
        }
    )
    manager = create_manager(settings)
    async with manager.enter_context(linkd.Contexts.ROOT) as root:
        client = await root.get(SuggestionsBot)
        yield client.http
        await client.http.cleanup()

    await manager.close()
    await runner.cleanup()


async def test_a_request_that_times_out_does_not_block_the_next_one():
    is_stuck = True

    async def answer(request):
        if is_stuck:
            await asyncio.Event().wait()

        return web.json_response({"type": "NotFound"}, status=404)

    async with send_requests_to(answer) as http:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(http.delete_message("CHANNEL", "FIRST"), timeout=0.2)

        is_stuck = False
        with pytest.raises(stoat.NotFound):
            await asyncio.wait_for(http.delete_message("CHANNEL", "SECOND"), timeout=5)

        assert len(http.locks) == 0


async def test_requests_waiting_for_a_rate_limit_all_get_through():
    clock = asyncio.get_running_loop()
    window, limit = 0.2, 5
    used, resets_at = 0, 0.0

    async def answer(request):
        nonlocal used, resets_at
        if clock.time() > resets_at:
            used, resets_at = 0, clock.time() + window

        used += 1
        wait = max(0, int((resets_at - clock.time()) * 1000))
        headers = {
            "X-RateLimit-Bucket": "channel",
            "X-RateLimit-Remaining": str(max(0, limit - used)),
            "X-RateLimit-Reset-After": str(wait),
        }
        if used > limit:
            body = {"retry_after": wait}
            return web.json_response(body, status=429, headers=headers)

        return web.json_response({"type": "NotFound"}, status=404, headers=headers)

    async def remove(number):
        await asyncio.sleep(number * 0.005)
        with pytest.raises(stoat.NotFound):
            await http.remove_reactions_from_message("C", "M", "👍", user=str(number))

    async with send_requests_to(answer) as http:
        await asyncio.gather(*(remove(number) for number in range(50)))
