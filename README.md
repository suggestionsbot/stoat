# Suggestions for Stoat

A suggestions bot for [Stoat](https://stoat.chat). People post ideas and vote on them, and your staff approve or reject
them.

> [!NOTE]
> This bot is an experiment in AI-assisted development. AI writes much of the code, and a human supervises it.
> Suggestions for Discord is a separate project.

There hasn't been a release yet. Until there is, an update may mean starting again with an empty database.

## What it does

- Posts each suggestion as a card with 👍 and 👎 to vote with. Each person gets one vote.
- Lets staff approve or reject a suggestion, with a reason, and add a note to it.
- Can move approved and rejected suggestions to their own channels, with the final vote count.
- Messages the author when their suggestion is approved or rejected, or its note changes.

## Setting it up

You need Manage Server. The bot starts with the prefix `s!`, and mentioning it works too.

1. Give the bot these permissions: View Channel, Read Message History, Send Messages, Send Embeds, React, Manage Messages
   and Bypass Slowmode.
2. Run `s!config suggestions #your-channel` to choose where suggestions go.
3. Run `s!config` to check the settings. It also lists any permissions the bot is missing.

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

Fill in `STOAT_BOT_TOKEN` in `.env` and choose a `POSTGRES_PASSWORD`, then start the bot and its database:

```sh
docker compose up -d --build
```

`.env.example` explains the other settings, including how to use your own Stoat instance. The bot sends no telemetry
unless you turn it on.

## Your data

The bot stores suggestions, notes, reasons, and the names and IDs of the people who wrote or handled them.

- When a pending suggestion's card is deleted, the bot wipes its text and names after 30 days.
- When the bot is removed from a server, it deletes that server's data after 30 days. Adding it back before then keeps
  everything.

The clean up runs once a day, so it can take a day longer. Cards already posted in Stoat stay there.

## Getting help

Report bugs in [Issues](https://github.com/suggestionsbot/stoat/issues), and ask questions or share ideas in
[Discussions](https://github.com/suggestionsbot/stoat/discussions). For a security problem, follow
[SECURITY.md](SECURITY.md) instead.

## Contributing

[AGENTS.md](AGENTS.md) covers how the code is laid out, its rules and how to run the tests. [DESIGN.md](DESIGN.md) says
what the bot does and why.

## Licence

[AGPL-3.0](LICENSE)
