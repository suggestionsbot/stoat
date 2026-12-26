import logging

import pytest

from bot.logs import configure_logging


class Collector(logging.Handler):
    def __init__(self):
        super().__init__()
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


@pytest.mark.usefixtures("restore_logging")
def test_the_log_level_only_affects_stdout(capsys):
    configure_logging("INFO")
    telemetry = Collector()
    logging.getLogger().addHandler(telemetry)

    logging.getLogger("bot.client").debug("detail")

    assert "detail" not in capsys.readouterr().out
    assert telemetry.messages == ["detail"]


@pytest.mark.usefixtures("restore_logging")
def test_library_debug_logs_are_never_kept(capsys):
    configure_logging("DEBUG")

    logging.getLogger("bot.client").debug("from the bot")
    logging.getLogger("stoat.shard").debug("message content")

    output = capsys.readouterr().out
    assert "from the bot" in output
    assert "message content" not in output
