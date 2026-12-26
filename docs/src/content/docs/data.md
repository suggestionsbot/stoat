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

The database doesn't hold who voted, as votes are only reactions on the message in Stoat. Telemetry does record who
voted and which way, if the host has [turned it on](#logs-and-telemetry).

## When it deletes data

| What happens | What the bot does |
|---|---|
| Someone deletes a pending suggestion's message | Wipes its text, note, reason and all names 30 days later. The IDs stay |
| The bot is removed from a server | Deletes all of that server's data 30 days later |

If the bot is added back within 30 days, nothing is lost. The clean up runs once a day, so it can take a day longer.

Approved and rejected suggestions stay until the bot is removed from the server, even if you delete their message.

Cards already posted in Stoat stay there after the bot is removed. Delete those messages yourself if you want them gone.

## Logs and telemetry

The bot also logs what it does, including IDs. Debug logs hold the names of people who run commands. Whoever hosts the bot
decides how long to keep them, and can send them to a monitoring service, debug logs included.

Whoever hosts the bot can also turn on telemetry, which sends a record of each command and event to that service. It holds
IDs, but no names or anything people wrote:

- When someone votes on a pending suggestion, it records their user ID, which way they voted, and the IDs of the
  suggestion, server, channel and message. It doesn't record who reacts to finished suggestions or other messages.
- When a pending suggestion's message or channel is deleted, it records the ID of the channel, and of the message if that
  was what got deleted. It leaves out other deletions, unless the database fails while the bot checks one.

## The public bot

The maintainer of this project runs the public bot, the one our invite links add. Its telemetry is on, so its logs and the
records described above go to Grafana Cloud. The logs include debug logs, with the names of people who run commands. Grafana
Cloud keeps all of it for 14 days.

Our server also has a copy of the logs, without the debug logs. It stays until we replace the bot's container, which
happens with each update.

To ask about your data or have it deleted, [contact us on Discord](https://suggestions.gg/contact). Our
[privacy policy](/privacy/) covers the public bot and this website.
