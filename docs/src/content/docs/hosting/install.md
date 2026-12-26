---
title: Host the bot
description: Run your own copy with Docker Compose.
sidebar:
  order: 1
---

You need a computer that stays on, with Git and Docker with Compose.

You don't have to build the bot. These steps use our ready-made image, `ghcr.io/suggestionsbot/stoat`, and you can see
every version on [GitHub](https://github.com/suggestionsbot/stoat/pkgs/container/stoat). It only runs on x86 processors.
For an ARM one, such as a Raspberry Pi, [build it yourself](#build-it-yourself).

## 1. Create a bot

In Stoat, open your settings and go to **My Bots**. Create a bot and copy its token. Anyone with the token can control your
bot, so keep it private.

## 2. Download it

```sh
git clone https://github.com/suggestionsbot/stoat.git
cd stoat
cp .env.example .env
```

## 3. Fill in the settings

Open `.env` and set these two:

- `STOAT_BOT_TOKEN` is the token you copied.
- `POSTGRES_PASSWORD` is a password for the database. Use letters and numbers only, and choose it before you first start
  the bot. Changing it here later won't change it in the database.

The [settings page](/hosting/settings/) covers the rest.

## 4. Start it

```sh
docker compose up -d
```

Check that it connected:

```sh
docker compose logs bot
```

Look for `Connected to Stoat`. Then go back to **My Bots**, open your bot and choose **Invite Bot** to add it to your
server. The [setup guide](/guides/setup/) covers the rest.

The bot and its database can each use up to 256 MB of memory. If `docker stats` shows the bot close to that, raise its
`mem_limit` in `compose.yaml` and run the same command again.

## Send logs and traces to a monitoring service

This is optional, and off unless you turn it on. The bot can send its logs, traces and metrics to any service that accepts
OpenTelemetry over HTTP, such as Grafana Cloud. That includes the IDs and names of people who use the bot, so check that
you're happy for the service to hold them. [Your data](/data/#logs-and-telemetry) lists what is sent.

1. Get the service's OpenTelemetry (OTLP) address and login. In Grafana Cloud, open your stack in the
   [Cloud Portal](https://grafana.com/profile/org), find the **OpenTelemetry** tile and choose **Configure**. Create a token
   there, and it shows you both.
2. Add these to `.env`, with your own values:

   ```sh
   OTEL_ENABLED=true
   OTEL_EXPORTER_OTLP_ENDPOINT=https://otlp-gateway-your-region.grafana.net/otlp
   OTEL_EXPORTER_OTLP_HEADERS=Authorization=Basic%20your-key
   ```

   Keep the `%20`. If the service gives you `Basic your-key`, replace the space with it. Leave the headers line out if the
   service has no login.
3. Run `docker compose up -d` to restart the bot with the new settings.
4. Run `s!help` in your server, then look in the service for `suggestions-stoat`. Metrics can take a minute to arrive.

If nothing arrives, look for errors in `docker compose logs bot`. If the service runs on the same computer as the bot,
don't use `localhost` in its address, as inside the container that means the bot itself.

The [settings page](/hosting/settings/#telemetry) has more detail.

## Update it

```sh
git pull
docker compose pull
docker compose up -d
```

This gets the latest release. To stay on one version instead, replace `latest` in `compose.yaml` with its number.

The bot updates its database when it starts. Security fixes only go into the latest version, so keep yours up to date.

## Build it yourself

To run your own changes, or to use an ARM processor, build the bot from the code you downloaded:

```sh
docker compose -f compose.dev.yaml up -d --build
```

Use this command to update it too, after `git pull`. The newest code may not be in a release yet.

This also opens the database on port 5432, but only to the same computer. If Docker says the port is already in use, you
probably have another Postgres running. Delete the `ports` section from `compose.dev.yaml` and start it again.

## Back it up

Everything is in the database. To save a copy:

```sh
docker compose exec -T database pg_dump -U suggestions suggestions > backup.sql
```

To put a copy back, run these in order. The second command deletes everything in the current database:

```sh
docker compose stop bot
docker compose exec database dropdb -U suggestions suggestions
docker compose exec database createdb -U suggestions suggestions
docker compose exec -T database psql -U suggestions suggestions < backup.sql
docker compose start bot
```

The backup holds people's names and what they wrote, so store it somewhere private.

## Stop it

```sh
docker compose down
```

Your data stays. Adding `--volumes` would delete the database too.

## Run only one copy

Start one copy of the bot for each token. Two copies would both answer every command.

## Have us host it

If you'd like us to run a copy for you, [ask us on Discord](https://suggestions.gg/contact).
