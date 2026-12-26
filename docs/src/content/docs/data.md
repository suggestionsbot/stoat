---
title: Your data
description: What the bot stores and when it deletes it.
---

This covers every copy of the bot. Whoever hosts the copy you use can see its database and logs. If you use ours, see
[the public bot](#the-public-bot) too.

## What it stores

For each server, the bot stores the prefix and channels you've set. For each suggestion, it stores:

- the text, any note and any reason
- the name and ID of the author, and of the staff who resolved it or wrote the note
- the final number of votes
- the IDs of the server, channel and message
- when each of these happened

It doesn't store who voted. Votes are only reactions on the message in Stoat.

## When it deletes data

| What happens | What the bot does |
|---|---|
| Someone deletes a pending suggestion's message | Wipes its text, note, reason and all names 30 days later. The IDs stay |
| The bot is removed from a server | Deletes all of that server's data 30 days later |

If the bot is added back within 30 days, nothing is lost. The clean up runs once a day, so it can take a day longer.

Approved and rejected suggestions stay until the bot is removed from the server, even if you delete their message.

Cards already posted in Stoat stay there after the bot is removed. Delete those messages yourself if you want them gone.

## Logs

The bot also logs what it does, including IDs. Debug logs hold the names of people who run commands. Whoever hosts the bot
decides how long to keep them, and can send them to a monitoring service, debug logs included.

## The public bot

The maintainer of this project runs the public bot, the one our invite links add. Its telemetry is on, so its logs go to
Grafana Cloud. They include the debug logs, with the names of people who run commands. Logs are kept for 14 days.

To ask about your data or have it deleted, [contact us on Discord](https://suggestions.gg/contact).
