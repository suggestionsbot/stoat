---
title: Host the bot
description: Run your own copy with Docker Compose.
sidebar:
  order: 1
---

You need a computer that stays on, with Git and Docker with Compose.

:::note
There hasn't been a release yet. Until there is, an update may mean starting again with an empty database.
:::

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
docker compose up -d --build
```

Check that it connected:

```sh
docker compose logs bot
```

Look for `Connected to Stoat`. Then add the bot to your server and [set it up](/guides/setup/).

## Update it

```sh
git pull
docker compose up -d --build
```

The bot updates its database when it starts. Security fixes only go into the latest version, so keep yours up to date.

## Back it up

Everything is in the database. To save a copy:

```sh
docker compose exec -T database pg_dump -U suggestions suggestions > backup.sql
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

If you'd like us to run a copy for you, [get in touch](https://suggestions.gg/contact).
