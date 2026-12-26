import copy
import logging
import sys
from contextvars import ContextVar
from typing import Final

LOG_DETAILS: Final[ContextVar[dict[str, str] | None]] = ContextVar(
    "log_details", default=None
)
"""What the command or event being handled is about. Set by track()."""


def add_details(record: logging.LogRecord) -> logging.LogRecord:
    """A filter that gives telemetry each detail as its own field."""
    # A copy, as every handler gets the same record
    record = copy.copy(record)
    record.__dict__.update(LOG_DETAILS.get() or {})
    return record


def add_details_as_text(record: logging.LogRecord) -> logging.LogRecord:
    details = LOG_DETAILS.get() or {}
    text = " ".join(f"{name}={value}" for name, value in details.items())
    record = copy.copy(record)
    record.details = f" [{text}]" if text else ""
    return record


def configure_logging(log_level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    # The level goes on the handler so telemetry can still receive the bot's debug logs
    handler.setLevel(log_level)
    handler.addFilter(add_details_as_text)
    logging.basicConfig(
        format="%(asctime)s %(levelname)s %(name)s: %(message)s%(details)s",
        # Debug logs from libraries could include what people write in messages
        level=logging.INFO,
        handlers=[handler],
        force=True,
    )
    logging.getLogger("bot").setLevel(logging.DEBUG)
