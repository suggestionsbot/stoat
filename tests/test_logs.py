import logging

import pytest

from bot.logs import configure_logging


@pytest.fixture(autouse=True)
def restore_logging():
    root, bot = logging.getLogger(), logging.getLogger("bot")
    before = (root.handlers, root.level, bot.level)
    yield
    root.handlers = before[0]
    root.setLevel(before[1])
    bot.setLevel(before[2])


class Collector(logging.Handler):
    def __init__(self):
        super().__init__()
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


def test_the_log_level_only_affects_stdout(capsys):
    configure_logging("INFO")
    telemetry = Collector()
    logging.getLogger().addHandler(telemetry)

    logging.getLogger("bot.client").debug("detail")

    assert "detail" not in capsys.readouterr().out
    assert telemetry.messages == ["detail"]


def test_library_debug_logs_are_never_kept(capsys):
    configure_logging("DEBUG")

    logging.getLogger("bot.client").debug("from the bot")
    logging.getLogger("stoat.shard").debug("message content")

    output = capsys.readouterr().out
    assert "from the bot" in output
    assert "message content" not in output
