---
title: Approve, reject and add notes
description: How staff handle suggestions.
sidebar:
  order: 3
---

Staff are people with the Manage Messages permission across the whole server, plus the server's owner. Having it in only
one channel isn't enough.

## Approve or reject

The easiest way is to reply to the suggestion's card:

```
s!approve Great idea, we'll add it this week
s!reject We already have a channel for this
```

The reason is optional. Without a reply, put the suggestion ID from the top of the card first:

```
s!approve k4t9-x2mw Great idea, we'll add it this week
```

The bot counts the votes and updates the card with the decision, the reason, the totals and your name. If your server has
a [channel for that decision](/guides/setup/#move-finished-suggestions), the card moves there. The author gets a direct
message.

**You can't undo a decision** or reopen a suggestion.

:::caution
If you reply to a card and mistype an ID, the bot uses the card you replied to, and the mistyped ID becomes part of the
reason. When you reply, leave the ID out.
:::

## Add a note

Use a note to say something without closing the vote, such as that an idea is planned:

```
s!note k4t9-x2mw Planned for January
s!removenote k4t9-x2mw
```

These work as replies too. Each suggestion has one note, so adding another replaces it. You can also change the note on a
suggestion that's already approved or rejected.

## What people can see

Reasons and notes are public. The card shows who approved or rejected the suggestion and who wrote the note. Both can be
about 250 characters.

## Delete a suggestion

Delete its message. The bot then treats the suggestion as deleted, and nobody can approve or reject it. This is final, and
the author isn't told.

Deleting the suggestions channel does the same to every pending suggestion in it.
