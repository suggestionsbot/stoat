---
title: Set up the bot
description: Add the bot, give it its permissions and choose where suggestions go.
sidebar:
  order: 1
---

You need the Manage Server permission. It has to come from your role across the whole server, not from one channel's
settings. The server's owner can always change the settings.

## 1. Add the bot

[Invite Suggestions to your server](https://stoat.chat/bot/01MANMN6VC6DYM40EMM0YB371A). It's free.

If you host your own copy, use its own invite link. In Stoat, go to **My Bots**, open your bot and choose
**Copy Invite URL**.

## 2. Give the bot its permissions

Stoat doesn't give the bot a role when you add it. In your server's settings, create a role with these permissions, then
give that role to the bot:

| Permission | What goes wrong without it |
|---|---|
| View Channel | The bot can't use the channel at all |
| Read Message History | It can't count votes or update suggestions |
| Send Messages | It can't post suggestions |
| Send Embeds | It can't post suggestions |
| React | People can't vote |
| Manage Messages | People can vote both ways, and the bot can't tidy up finished suggestions |
| Bypass Slowmode | Slowmode can stop it from posting |
| Use External Emojis | It can't post or update suggestions with emoji from other servers |

## 3. Choose the suggestions channel

```
s!config suggestions #suggestions
```

Type `#` and pick a channel, or use the channel's name or ID.

## 4. Check it

```
s!config
```

This shows your settings and lists any permissions the bot is missing. Then try `s!suggest` to send a first suggestion.

## Move finished suggestions

By default, a suggestion stays where it is when staff approve or reject it. To move them to other channels:

```
s!config approved #approved
s!config rejected #rejected
```

Both can use the same channel. To stop moving them, use `off` instead of a channel, such as `s!config approved off`.

In those channels, the bot needs the same permissions except React and Manage Messages. When it moves a suggestion, it
posts a new card and deletes the original.

## Change the prefix

Commands start with `s!` unless you change it:

```
s!config prefix ?
```

A prefix can be up to 10 characters, without spaces or backticks. Mentioning the bot always works too, so you can't lock
yourself out.
