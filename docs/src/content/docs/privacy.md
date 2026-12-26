---
title: Privacy policy
description: What the public bot and this website collect, who receives it and how to have it deleted.
---

Last updated: December 27, 2026

This policy covers the public Suggestions bot on [Stoat](https://stoat.chat), the one our invite links add, and this
website, stoat.suggestions.gg. Together they are "the Service". Oof Software Limited ("we", "us") runs both. By using the
Service, you agree to this policy.

## What we collect

### When you use the bot

- **Suggestions:** the text of each suggestion, any staff note and reason, and the final number of votes.
- **People:** the Stoat user ID and name of the author, and of the staff who resolve a suggestion or write its note.
- **Servers:** the server's ID, its prefix and the channels chosen for suggestions, plus the IDs of the channel and
  message each suggestion is in.
- **Commands:** which command you ran and when, with your user ID and name, and the IDs of the server, channel and
  message.
- **Votes:** your user ID, which way you voted, when, on which suggestion and in which server. We keep this in our logs and
  telemetry, not with the suggestion.
- **Deleted messages:** when a pending suggestion's message is deleted, the IDs of the message and channel. We only record
  other deleted messages if our database fails while the bot checks whether they were suggestions.

Stoat sends the bot every message in the channels it can see, so that it can spot commands. We don't save messages that
aren't commands. If the bot hits an unexpected error, the details we log could include text from the command you ran.

[Your data](/data/) has more detail on what the bot stores.

### When you visit this website

We run our own copy of Plausible Analytics to see how many people visit and which pages they read. It records the page, the
site you came from, your browser, operating system and type of device, your rough location, and how long you spend on the
page and how far you scroll. It doesn't use cookies or store your IP address.

The website has no adverts or accounts. It saves your choice of light or dark theme in your browser and doesn't send it to
us. Cloudflare hosts the website, and handles details such as your IP address to deliver it.

## How we use it

We use this information to:

- run the bot and the website
- find and fix problems
- answer your questions and requests
- understand how the bot and website are used, so we can improve them

## Who we share it with

We don't sell your information. We only share it with the companies that help us run the Service, or when the law requires
it:

- **Hetzner** hosts the bot's server and database, with the data stored in Europe. See its
  [privacy policy](https://www.hetzner.com/legal/privacy-policy/).
- **Grafana Labs** stores our logs and telemetry in Grafana Cloud. See its
  [privacy policy](https://grafana.com/legal/privacy-policy/).
- **Cloudflare** hosts this website. See its [privacy policy](https://www.cloudflare.com/privacypolicy/).

The bot posts suggestions, names, decisions and notes in your server, where anyone who can see the channel can read them.
Stoat handles those messages under [its own privacy policy](https://stoat.chat/legal/privacy).

These companies may store or handle information in other countries, under their own policies.

## How long we keep it

| What | How long |
|---|---|
| Suggestions and server settings | Until 30 days after the bot is removed from the server |
| Suggestions whose message is deleted while pending | We wipe the text, note, reason and names 30 days later. The rest stays as long as other suggestions |
| Logs and telemetry in Grafana Cloud | 14 days |
| Logs on our own server | Until we next update the bot |

The clean up runs once a day, so deleting something can take a day longer. Messages the bot has posted in Stoat stay until
someone deletes them there.

## Having your data deleted

You can ask us to delete your data. [Contact us on Discord](https://suggestions.gg/contact) with your Stoat user ID.

## Security

We take reasonable steps to protect your information from being accessed, changed or lost, but no service can promise
complete security. If you find a security problem, follow our
[security policy](https://github.com/suggestionsbot/stoat/security/policy).

## Changes to this policy

We may update this policy. We'll post the new version here with a new date, and announce it on our Discord server.

## Contact us

If you have a question about this policy, [contact us on Discord](https://suggestions.gg/contact).
