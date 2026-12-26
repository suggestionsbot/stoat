# Suggestions for Stoat

A suggestions bot for [Stoat](https://stoat.chat). People post ideas and vote on them, and your staff approve or reject
them.

> [!NOTE]
> This bot is an experiment in AI-assisted development. AI writes much of the code, and a human supervises it.
> Suggestions for Discord is a separate project.

## What it does

- Posts each suggestion as a card with 👍 and 👎 to vote with. Each person gets one vote.
- Lets staff approve or reject a suggestion, with a reason, and add a note to it.
- Can move approved and rejected suggestions to their own channels, with the final vote count.
- Messages the author when their suggestion is approved or rejected, or its note changes.

## Setting it up

You need Manage Server. The bot starts with the prefix `s!`, and mentioning it works too.

1. [Add the bot to your server](https://stoat.chat/bot/01MANMN6VC6DYM40EMM0YB371A).
2. Create a role for the bot with these permissions, then give it to the bot: View Channel, Read Message History, Send
   Messages, Send Embeds, React, Manage Messages, Bypass Slowmode and Use External Emojis.
3. Run `s!config suggestions #your-channel` to choose where suggestions go.
4. Run `s!config` to check the settings. It also lists any permissions the bot is missing.

## Commands

| Command | Who can use it | What it does |
|---|---|---|
| `s!suggest <text>` | Everyone | Sends a suggestion for people to vote on |
| `s!approve <suggestion ID> [reason]` | Manage Messages | Approves a suggestion |
| `s!reject <suggestion ID> [reason]` | Manage Messages | Rejects a suggestion |
| `s!note <suggestion ID> <text>` | Manage Messages | Adds a note to a suggestion, or replaces it |
| `s!removenote <suggestion ID>` | Manage Messages | Removes the note |
| `s!config` | Manage Server | Shows the settings. `s!help` lists the commands that change them |
| `s!help` | Everyone | Lists every command |

Staff can also reply to a suggestion's card instead of typing its ID, such as `s!approve Great idea`.

## Hosting it yourself

You need Git, Docker with Compose, and a bot token from Stoat's settings, under My Bots.

```sh
git clone https://github.com/suggestionsbot/stoat.git
cd stoat
cp .env.example .env
```

Fill in `STOAT_BOT_TOKEN` in `.env` and choose a `POSTGRES_PASSWORD`, then start the bot and its database. This
downloads our [ready-made image](https://github.com/suggestionsbot/stoat/pkgs/container/stoat), so there is nothing to build:

```sh
docker compose up -d
```

To run your own changes to the code, use `docker compose -f compose.dev.yaml up -d --build` instead.

`.env.example` explains the other settings, including how to use your own Stoat instance. The bot sends no telemetry
unless you turn it on.

## Getting help

Report bugs in [Issues](https://github.com/suggestionsbot/stoat/issues), and ask questions or share ideas in
[Discussions](https://github.com/suggestionsbot/stoat/discussions). For a security problem, follow
[SECURITY.md](SECURITY.md) instead.

## Contributing

[AGENTS.md](AGENTS.md) covers how the code is laid out, its rules and how to run the tests. [DESIGN.md](DESIGN.md) says
what the bot does and why.

## Licence

[AGPL-3.0](LICENSE)
