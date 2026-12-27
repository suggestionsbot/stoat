---
title: Settings
description: Every environment variable the bot reads.
sidebar:
  order: 2
---

The bot reads its settings from environment variables. With Compose, put them in `.env` and run `docker compose up -d` to
apply them. If a setting is missing or wrong, the bot says which one and stops.

| Setting | Default | What it does |
|---|---|---|
| `STOAT_BOT_TOKEN` | None, required | Your bot's token |
| `POSTGRES_PASSWORD` | `suggestions` | The database password. Only Compose uses this |
| `DATABASE_URL` | Set by Compose | Where the database is. Only needed without Compose |
| `DEFAULT_PREFIX` | `s!` | What commands start with. Each server can change its own |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL` |
| `OTEL_ENABLED` | `false` | Turns on [telemetry](#telemetry) |

## Use your own Stoat instance

The bot connects to stoat.chat unless you set these:

| Setting | Example | What it is |
|---|---|---|
| `STOAT_API_URL` | `https://api.stoat.chat` | The API's address |
| `STOAT_WS_URL` | `wss://events.stoat.chat` | The address for events |
| `STOAT_APP_URL` | `https://stoat.chat` | Where people open Stoat in a browser. Links to suggestions start with this |

Set both `STOAT_API_URL` and `STOAT_WS_URL`, or neither. The bot won't start with only one, because it could send your
token to stoat.chat.

We've only tested the bot on stoat.chat so far.

## Use your own database

The bot needs Postgres. Set `DATABASE_URL` in this format:

```
postgresql://user:password@localhost:5432/suggestions
```

If your provider's address includes `channel_binding`, remove that option, as the bot can't use it.

Special characters in the password must be URL encoded. The `compose.yaml` in the repo always uses its own database, so
change it there if you use Compose.

## Logs

Logs always go to the container's output, even with [telemetry](#telemetry) on. Docker keeps them until the container is
removed, unless you [limit their size](https://docs.docker.com/engine/logging/configure/).

Each line about a command or event ends with the IDs of the server, channel, user and suggestion involved.

At `DEBUG`, the logs also show who ran each command, with their name, and why the bot refused one. Look there too if a
server hasn't given the bot a permission it needs.

The bot doesn't log what people write in suggestions, reasons or notes. The one exception is an unexpected error, where
the details could include text from the command that failed.

## Telemetry

The bot sends nothing unless you set `OTEL_ENABLED=true`. It then sends logs, traces and metrics to your OpenTelemetry
service over HTTP. OpenTelemetry's own variables say where:

| Setting | What it is |
|---|---|
| `OTEL_EXPORTER_OTLP_ENDPOINT` | The address of the service |
| `OTEL_EXPORTER_OTLP_HEADERS` | Any login it needs, such as `Authorization=Basic%20your-key` |
| `OTEL_SERVICE_NAME` | The name to show. `suggestions-stoat` by default |

This always includes the bot's debug logs, whatever `LOG_LEVEL` is, so the service receives the names of people who run
commands.

If the service is down, the bot logs a warning and keeps working. If a setting is wrong, the bot stops before telemetry
starts, so look for that error in the container's output.
