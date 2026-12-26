from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

LOG_LEVELS: Final = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


class InvalidSettings(Exception):
    """The environment is missing a setting, or one can't be used."""


@dataclass(frozen=True)
class Settings:
    bot_token: str = field(repr=False)
    database_url: str = field(repr=False)
    api_url: str
    websocket_url: str
    app_url: str
    default_prefix: str
    log_level: str
    is_telemetry_on: bool


def read_setting(environ: Mapping[str, str], name: str) -> str | None:
    # Compose passes a setting left blank in .env as an empty string
    return environ.get(name, "").strip() or None


def read_database_url(environ: Mapping[str, str]) -> str:
    url = read_setting(environ, "DATABASE_URL")
    if url is None:
        msg = "DATABASE_URL is not set"
        raise InvalidSettings(msg)

    try:
        parsed = make_url(url)

    except (ArgumentError, ValueError):
        # The original error can include part of the password
        msg = "DATABASE_URL can't be read. Special characters in it must be URL encoded"
        raise InvalidSettings(msg) from None

    if parsed.drivername not in {"postgres", "postgresql", "postgresql+asyncpg"}:
        msg = "DATABASE_URL must start with postgresql://"
        raise InvalidSettings(msg)

    if "channel_binding" in parsed.query:
        # Some hosted databases add it. Ignoring it would drop a check they asked for
        msg = "DATABASE_URL can't use channel_binding, as asyncpg doesn't support it"
        raise InvalidSettings(msg)

    parsed = parsed.set(drivername="postgresql+asyncpg")
    if "sslmode" in parsed.query:
        # Hosted databases use this name, but asyncpg calls it ssl
        ssl = parsed.query["sslmode"]
        parsed = parsed.difference_update_query(["sslmode"])
        parsed = parsed.update_query_dict({"ssl": ssl})

    return parsed.render_as_string(hide_password=False)


def read_stoat_addresses(environ: Mapping[str, str]) -> tuple[str, str]:
    api_url = read_setting(environ, "STOAT_API_URL")
    websocket_url = read_setting(environ, "STOAT_WS_URL")
    if api_url is None and websocket_url is None:
        return "https://api.stoat.chat", "wss://events.stoat.chat"

    if api_url is None or websocket_url is None:
        # Using stoat.chat for the missing one would send it the token
        msg = "Set both STOAT_API_URL and STOAT_WS_URL, or neither"
        raise InvalidSettings(msg)

    if not api_url.startswith(("https://", "http://")):
        msg = "STOAT_API_URL must start with https:// or http://"
        raise InvalidSettings(msg)

    if not websocket_url.startswith(("wss://", "ws://")):
        msg = "STOAT_WS_URL must start with wss:// or ws://"
        raise InvalidSettings(msg)

    return api_url, websocket_url


def load_settings(environ: Mapping[str, str]) -> Settings:
    bot_token = read_setting(environ, "STOAT_BOT_TOKEN")
    if bot_token is None:
        msg = "STOAT_BOT_TOKEN is not set"
        raise InvalidSettings(msg)

    default_prefix = read_setting(environ, "DEFAULT_PREFIX") or "s!"
    if len(default_prefix.split()) > 1:
        msg = "DEFAULT_PREFIX can't contain spaces"
        raise InvalidSettings(msg)

    log_level = (read_setting(environ, "LOG_LEVEL") or "INFO").upper()
    if log_level not in LOG_LEVELS:
        msg = f"LOG_LEVEL must be one of {', '.join(LOG_LEVELS)}"
        raise InvalidSettings(msg)

    otel_enabled = (read_setting(environ, "OTEL_ENABLED") or "false").lower()
    if otel_enabled not in {"true", "false"}:
        msg = "OTEL_ENABLED must be true or false"
        raise InvalidSettings(msg)

    api_url, websocket_url = read_stoat_addresses(environ)
    app_url = read_setting(environ, "STOAT_APP_URL") or "https://stoat.chat"
    if not app_url.startswith(("https://", "http://")):
        msg = "STOAT_APP_URL must start with https:// or http://"
        raise InvalidSettings(msg)

    return Settings(
        bot_token=bot_token,
        database_url=read_database_url(environ),
        api_url=api_url,
        websocket_url=websocket_url,
        app_url=app_url.rstrip("/"),
        default_prefix=default_prefix,
        log_level=log_level,
        is_telemetry_on=otel_enabled == "true",
    )
