---
title: Fix a problem
description: What to check when something doesn't work.
sidebar:
  order: 5
---

Start with `s!config`. It lists any permissions the bot is missing in your channels, and what each one breaks.

## The bot doesn't answer

- Check that it has View Channel and Send Messages in the channel you're using.
- Your server may have a different prefix. Mention the bot instead, such as `@Suggestions help`.

## People can vote both ways

The bot needs Manage Messages in the suggestions channel to remove someone's first vote. Votes made while the bot is
offline can also count both ways.

## It says I can't use a command

`approve`, `reject`, `note` and `removenote` need Manage Messages. `config` needs Manage Server. Both have to come from
your role across the whole server, because the bot ignores permissions that only one channel gives you.

## It can't find the suggestion

Suggestion IDs look like `k4t9-x2mw` and are at the top of the card. An ID only works in the server the suggestion was
sent in.

## Someone else is changing the suggestion

Two people used a command on it at the same time. If nothing happens, try again in two minutes.

## The original card is still there

The suggestion was approved or rejected, but the bot couldn't tidy up. Check that it has Manage Messages in that channel,
then run the same command again. It keeps the first decision and finishes the job.

## Something else went wrong

If the bot shows you a reference, [report it on GitHub](https://github.com/suggestionsbot/stoat/issues) and include the
reference. Leave out private messages and tokens, as anyone can read an issue.
