import asyncio

import pytest
import stoat

from bot import app
from bot.app import ConnectionEnded, run_until_stopped
from bot.settings import load_settings

SETTINGS = load_settings(
    {"STOAT_BOT_TOKEN": "token", "DATABASE_URL": "postgresql://localhost/unused"}
)


class FakeClient:
    def __init__(self, *, stays_connected=True, error=None):
        self.stays_connected = stays_connected
        self.error = error
        self.calls = []

    async def start(self):
        if self.error:
            raise self.error

        if self.stays_connected:
            await asyncio.Event().wait()

    async def clean_up_daily(self):
        try:
            await asyncio.Event().wait()

        finally:
            self.calls.append("stop clean up")

    async def finish_running_commands(self, timeout):
        self.calls.append("finish commands")

    async def close(self):
        self.calls.append("close")


async def test_a_stop_signal_finishes_commands_then_closes(monkeypatch):
    monkeypatch.setattr(app, "listen_for_stop_signals", lambda stop: stop.set())
    client = FakeClient()

    await asyncio.wait_for(run_until_stopped(client), timeout=5)  # ty: ignore[invalid-argument-type]

    assert client.calls == ["stop clean up", "finish commands", "close"]


@pytest.mark.parametrize(
    ("client", "expected"),
    [
        (FakeClient(stays_connected=False), ConnectionEnded),
        (FakeClient(error=ValueError()), ValueError),
    ],
)
async def test_losing_the_connection_for_good_is_an_error(client, expected, monkeypatch):
    monkeypatch.setattr(app, "listen_for_stop_signals", lambda stop: None)

    with pytest.raises(expected):
        await asyncio.wait_for(run_until_stopped(client), timeout=5)

    assert client.calls == ["stop clean up", "finish commands", "close"]


def test_invalid_settings_stop_the_bot_with_a_clear_message(monkeypatch):
    monkeypatch.setattr(app.os, "environ", {})

    with pytest.raises(SystemExit, match="STOAT_BOT_TOKEN is not set"):
        app.main()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ConnectionEnded(), "ConnectionEnded"),
        (stoat.AuthenticationError({}), "Stoat rejected STOAT_BOT_TOKEN"),
    ],
)
def test_an_error_that_stops_the_bot_is_logged(monkeypatch, caplog, error, expected):
    async def fail(settings):
        raise error

    monkeypatch.setattr(app, "load_settings", lambda environ: SETTINGS)
    monkeypatch.setattr(app, "configure_logging", lambda level: None)
    monkeypatch.setattr(app, "run_bot", fail)

    with pytest.raises(SystemExit) as stopped:
        app.main()

    assert stopped.value.code == 1
    assert expected in caplog.text
