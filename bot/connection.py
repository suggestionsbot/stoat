import asyncio
import logging
from typing import Any, Final
from weakref import WeakValueDictionary

import aiohttp
import stoat
from stoat.adapter import (
    AIOHTTPAdapter,
    HTTPResponse,
    HTTPWebSocket,
    WebSocketConnectionFailure,
)
from stoat.http import DefaultRateLimiter
from stoat.routes import CompiledRoute, Route
from stoat.shard import Reconnect

log = logging.getLogger(__name__)

CONNECTION_ERRORS: Final = (
    Reconnect,
    WebSocketConnectionFailure,
    stoat.ConnectError,
    aiohttp.ClientError,
    OSError,
)
INVALID_TOKEN: Final = "InvalidSession"  # noqa: S105


def get_refusal_reason(error: stoat.AuthenticationError) -> str | None:
    return error.payload.get("data", {}).get("type")


class QueueingHTTPClient(stoat.HTTPClient):
    """stoat.py's requests, but the same kind to the same channel go one at a time.

    stoat.py has its own lock for this, but never releases it if a request fails or times
    out. Everything else in that channel would then wait until the bot restarts. Without
    a lock, requests waiting for a rate limit are all sent at once, and some are dropped.
    """

    def __init__(self, token: str, **options: Any) -> None:  # noqa: ANN401
        limiter = DefaultRateLimiter(no_concurrent_block=True)
        super().__init__(token, rate_limiter=limiter, **options)
        # Forgets each lock once no request is using it
        self.locks: WeakValueDictionary[tuple[Route, str], asyncio.Lock] = (
            WeakValueDictionary()
        )

    async def raw_request(self, route: CompiledRoute, **options: Any) -> HTTPResponse:  # noqa: ANN401
        key = (route.route, route.build_ratelimit_key())
        async with self.locks.setdefault(key, asyncio.Lock()):
            return await super().raw_request(route, **options)


class HeartbeatAdapter(AIOHTTPAdapter):
    """Without a heartbeat, a dead connection looks online but misses every event."""

    heartbeat: float = 30

    async def websocket(
        self,
        url: str,
        **kwargs: Any,  # noqa: ANN401
    ) -> HTTPWebSocket:
        return await super().websocket(url, heartbeat=self.heartbeat, **kwargs)


class ReconnectingShard(stoat.ShardImpl):
    """stoat.py's connection, but it also retries failed logins."""

    retry_delay: float = 5

    def __init__(self, token: str, **options: Any) -> None:  # noqa: ANN401
        # stoat.py's own retries have no delay, so an outage would flood Stoat
        super().__init__(token, retries=1, **options)

    async def connect(self) -> None:
        while not self._closed:
            try:
                await super().connect()

            except stoat.AuthenticationError as error:
                reason = get_refusal_reason(error)
                if reason == INVALID_TOKEN:
                    raise

                log.warning("Stoat refused the login (%s), trying again", reason)

            except CONNECTION_ERRORS as error:
                log.warning(
                    "Lost connection to Stoat (%s), trying again", type(error).__name__
                )

            else:
                return

            await self.discard_socket()
            await asyncio.sleep(self.retry_delay)

    async def discard_socket(self) -> None:
        socket, self._socket = self._socket, None
        if socket is not None:
            await socket.close()
