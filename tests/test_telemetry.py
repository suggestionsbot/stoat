import asyncio
import gzip
import logging
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from bot import telemetry
from bot.logs import LOG_DETAILS, configure_logging
from bot.models import SuggestionState
from bot.services.config import ConfigService
from bot.services.resolving import ResolveService
from bot.services.suggestions import SuggestionService
from bot.services.votes import DOWN, UP, VoteService
from tests.servers import IDEAS, SERVER, run
from tests.suggestions import change_rows, get_row, vote

PROGRAM = """
import logging
import os
from bot.logs import configure_logging
from bot.telemetry import configure_telemetry, track

configure_logging(os.environ.get("LOG_LEVEL", "ERROR"))
configure_telemetry()
with track("suggest", server_id="SERVER-1"):
    logging.getLogger("bot.commands").debug("from the bot")
    logging.getLogger("library").debug("from a library")
    logging.getLogger("library").info("library news")
"""


@pytest.fixture
def spans(monkeypatch):
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(telemetry, "TRACER", provider.get_tracer("test"))
    return exporter


@pytest.fixture
def collector():
    """An OpenTelemetry service that keeps what it is sent."""
    received = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)

            received[self.path] = received.get(self.path, b"") + body
            self.send_response(200)
            self.end_headers()

        def log_message(self, format, *args):  # noqa: A002
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield SimpleNamespace(url=f"http://127.0.0.1:{server.server_port}", received=received)
    server.shutdown()
    server.server_close()


def run_program(url, **extra):
    environ = os.environ | {
        "OTEL_EXPORTER_OTLP_ENDPOINT": url,
        "OTEL_EXPORTER_OTLP_TIMEOUT": "1",
        **extra,
    }
    return subprocess.run(  # noqa: S603
        [sys.executable, "-c", PROGRAM],
        env=environ,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_everything_is_sent_before_the_bot_exits(collector):
    result = run_program(collector.url)

    assert (result.returncode, result.stdout) == (0, "")
    logs = collector.received["/v1/logs"]
    assert b"from the bot" in logs
    assert b"server_id" in logs
    assert b"SERVER-1" in logs
    assert b"library news" in logs
    assert b"from a library" not in logs
    assert b"suggestions-stoat" in logs
    assert b"suggest" in collector.received["/v1/traces"]
    assert b"bot.handler.duration" in collector.received["/v1/metrics"]


def test_a_mistyped_header_is_reported_without_its_key(collector):
    headers = "Authorization: Basic frogs"
    result = run_program(
        collector.url, OTEL_EXPORTER_OTLP_HEADERS=headers, LOG_LEVEL="WARNING"
    )

    assert "Ignored an OpenTelemetry header" in result.stdout
    assert "frogs" not in result.stdout + result.stderr


def test_an_outage_does_not_stop_the_bot():
    assert run_program("http://127.0.0.1:1").returncode == 0


async def test_commands_become_spans_without_what_people_wrote(
    bot, member, platform, spans, monkeypatch
):
    await run(bot, member, "s!suggest Secret frogs")
    await run(bot, member, "s!suggest Secret frogs")

    async def fail(*args, **kwargs):
        msg = "Secret frogs"
        raise ValueError(msg)

    monkeypatch.setattr(SuggestionService, "submit", fail)
    await run(bot, member, "s!suggest Secret frogs")

    worked, refused, failed = spans.get_finished_spans()
    assert {span.name for span in (worked, refused, failed)} == {"suggest"}
    row = await get_row(bot)
    assert worked.attributes == {
        "server_id": SERVER,
        "channel_id": "COMMANDS",
        "message_id": "MESSAGE",
        "user_id": "MEMBER",
        "suggestion_id": row.sID,
    }
    # Being told to wait isn't a failure
    assert worked.status.status_code == refused.status.status_code == StatusCode.UNSET
    assert failed.status.status_code == StatusCode.ERROR
    assert failed.status.description == "ValueError"
    assert "Secret" not in failed.to_json()
    assert "Sam" not in worked.to_json()


async def test_subcommands_are_recorded_by_name(bot, manager, spans, monkeypatch):
    names = []
    metric = SimpleNamespace(
        add=lambda amount, labels: names.append(labels["handler"]),
        record=lambda seconds, labels: names.append(labels["handler"]),
    )
    monkeypatch.setattr(telemetry, "FAILURES", metric)
    monkeypatch.setattr(telemetry, "DURATION", metric)
    monkeypatch.setattr(ConfigService, "save", AsyncMock(side_effect=ValueError))

    await run(bot, manager, "s!config prefix ?")

    assert names == ["config prefix", "config prefix"]
    (span,) = spans.get_finished_spans()
    assert span.name == "config prefix"


async def test_refused_commands_say_why(bot, member, platform, caplog):
    caplog.set_level(logging.DEBUG, "bot")
    await run(bot, member, "s!suggest Secret frogs")
    await run(bot, member, "s!suggest Secret frogs")

    assert "Refused suggest: Ahh man so fast!" in caplog.text
    assert "Secret" not in caplog.text


async def test_only_deletions_of_pending_suggestions_are_recorded(bot, staff, spans):
    for message_id in ("CHAT", "CARD 1", "CARD 1"):
        event = SimpleNamespace(channel_id=IDEAS, message_id=message_id)
        await asyncio.create_task(bot.on_message_delete(event))

    (span,) = spans.get_finished_spans()
    assert span.attributes["message_id"] == "CARD 1"

    spans.clear()
    await bot.on_channel_delete(SimpleNamespace(channel_id=IDEAS))
    await asyncio.wait(bot.command_tasks)
    assert spans.get_finished_spans() == ()


async def test_votes_are_recorded_but_other_reactions_are_not(
    bot, member, platform, spans, monkeypatch
):
    durations = []
    metric = SimpleNamespace(record=lambda _, labels: durations.append(labels["handler"]))
    await run(bot, member, "s!suggest Frogs")
    row = await get_row(bot)
    spans.clear()
    monkeypatch.setattr(telemetry, "DURATION", metric)

    await vote(bot, platform, "FAN", UP, message_id="CHAT")
    assert (spans.get_finished_spans(), durations) == ((), [])

    await vote(bot, platform, "FAN", UP)
    await vote(bot, platform, "FAN", DOWN)

    first, second = spans.get_finished_spans()
    assert (first.attributes["vote"], second.attributes["vote"]) == ("up", "down")
    assert first.attributes["user_id"] == "FAN"
    assert first.attributes["suggestion_id"] == row.sID
    assert first.attributes["server_id"] == SERVER
    assert durations == ["message_react", "message_react"]

    await change_rows(bot, state=SuggestionState.APPROVED)
    await vote(bot, platform, "FAN", UP)

    *_, late = spans.get_finished_spans()
    assert late.attributes["suggestion_id"] == row.sID
    assert not {"user_id", "vote"} & set(late.attributes)


async def test_a_failed_event_is_marked(bot, platform, spans, monkeypatch):
    monkeypatch.setattr(VoteService, "handle_vote", AsyncMock(side_effect=OSError))
    event = SimpleNamespace(channel_id="C", message_id="CARD", user_id="A", emoji=UP)

    await bot.on_message_react(event)

    (span,) = spans.get_finished_spans()
    assert span.name == "message_react"
    assert span.status.description == "OSError"
    # It failed before finding out whether this was a suggestion
    assert "user_id" not in span.attributes


@pytest.mark.usefixtures("restore_logging")
async def test_an_unexpected_event_error_is_logged_but_not_in_the_span(
    bot, platform, spans, monkeypatch, capsys
):
    error = AsyncMock(side_effect=ValueError("Secret frogs"))
    monkeypatch.setattr(VoteService, "handle_vote", error)
    event = SimpleNamespace(channel_id="C", message_id="CARD", user_id="A", emoji=UP)

    configure_logging("ERROR")

    await bot.on_message_react(event)

    logged = capsys.readouterr().out
    assert "Secret frogs" in logged
    assert "message_react failed [handler=message_react channel_id=C" in logged
    (span,) = spans.get_finished_spans()
    assert span.status.description == "ValueError"
    assert "Secret" not in span.to_json()


@pytest.mark.usefixtures("restore_logging")
async def test_error_logs_say_what_they_were_about(bot, staff, monkeypatch, capsys):
    row = await get_row(bot)
    monkeypatch.setattr(ResolveService, "resolve", AsyncMock(side_effect=ValueError))
    configure_logging("ERROR")

    await run(bot, staff, f"s!approve {row.sID}")

    # The error is logged by another task, after the command has ended
    (line,) = [
        line
        for line in capsys.readouterr().out.splitlines()
        if "failed with reference" in line
    ]
    assert line.endswith(
        f"[handler=approve server_id={SERVER} channel_id=COMMANDS message_id=MESSAGE "
        f"user_id=STAFF suggestion_id={row.sID} author_id=MEMBER]"
    )
    assert LOG_DETAILS.get() is None
