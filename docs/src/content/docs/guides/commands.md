---
title: Commands
description: Every command, who can use it and what it does.
sidebar:
  order: 4
---

Commands start with `s!` unless your server has changed it. You can also mention the bot instead of using the prefix. In
the tables, `<this>` is required and `[this]` is optional.

## Everyone

| Command | What it does |
|---|---|
| `s!suggest <text>` | Sends a suggestion for people to vote on |
| `s!help` | Lists the commands. This one also works in direct messages |

## People with Manage Messages

| Command | What it does |
|---|---|
| `s!approve <suggestion ID> [reason]` | Approves a suggestion |
| `s!reject <suggestion ID> [reason]` | Rejects a suggestion |
| `s!note <suggestion ID> <text>` | Adds a note to a suggestion, or replaces it |
| `s!removenote <suggestion ID>` | Removes the note from a suggestion |

You can reply to a suggestion's card instead of typing its ID.

## People with Manage Server

| Command | What it does |
|---|---|
| `s!config` | Shows the settings and any permissions the bot is missing |
| `s!config suggestions <channel>` | Sets where suggestions are posted |
| `s!config approved <channel or off>` | Sets where approved suggestions go |
| `s!config rejected <channel or off>` | Sets where rejected suggestions go |
| `s!config prefix <prefix>` | Changes the prefix |

When a command works, the bot deletes the message you typed, unless it was `s!help`. If something goes wrong it leaves
your message there, so you can fix it and try again.

The bot also deletes its own answers in servers, after 30 seconds or longer if there is a lot to read. It keeps the
answer to `s!help`, answers in direct messages, and errors with a reference for you to report.
