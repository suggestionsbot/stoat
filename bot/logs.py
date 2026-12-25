import logging
import sys


def configure_logging(log_level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    # The level goes on the handler so telemetry can still receive the bot's debug logs
    handler.setLevel(log_level)
    logging.basicConfig(
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        # Debug logs from libraries could include what people write in messages
        level=logging.INFO,
        handlers=[handler],
        force=True,
    )
    logging.getLogger("bot").setLevel(logging.DEBUG)
