# Suggestions for Stoat: design

This is the design for a suggestions bot for [Stoat](https://stoat.chat) (formerly Revolt). Read it with `AGENTS.md`,
which covers how to work in this repo. If the two disagree, stop and ask the maintainer.

All steps of the [Build order](#build-order) are built.

## Goals

- Let a server's members submit suggestions and vote on them, and let staff approve, reject or comment on them.
- Stay small: one process, one Postgres database, one container.
- Work on stoat.chat and on self-hosted Stoat instances.
- Look and read like Suggestions v4, the Discord bot. They share no code and live in separate repos.
- Act as a trial of how well AI builds and maintains a project. The maintainer supervises.

**Not in v1:** a dashboard, premium features, image attachments, anonymous suggestions, a review queue, a server level
blocklist, editing a suggestion, reopening or changing a finished decision, translations, a DM opt-out, or Redis. Paid
hosting is also out of scope. The docs only say to get in touch.

## Facts about Stoat

Checked against the source of the Stoat backend (`stoatchat/stoatchat` at `83eab89d`, 23 December 2026) and stoat.py
(`7dff8842`, version 1.3.0a). The [prototype findings](#prototype-findings) cover what we have since
tested on stoat.chat.

| Fact | What it means here |
|---|---|
| No slash commands, buttons or modals | Commands use a prefix. Voting uses reactions |
| A message can list set reactions and restrict it to those (`MessageInteractions`) | Use this for the vote buttons. People can't add other emoji |
| Editing a message can't change its interactions | **Vote buttons stay on a suggestion that is edited in place.** See [Votes](#votes) |
| Message text and embed descriptions share one limit, 2,000 by default. It is counted in **UTF-8 bytes**, not characters | See [Text limits](#text-limits) |
| Embeds have a title (100 at most), description, colour, icon, link and media. There are no fields | Lay the card out in the description |
| Mentions are only read from message content, not embeds | Text from users only ever goes in an embed, so it can't ping anyone |
| Removing someone else's reaction needs Manage Messages, and gives "not found" if it isn't there | Treat "not found" as success when removing the opposite vote |
| A bot can DM anyone it shares a server with, unless one has blocked the other | A DM can fail. That is never an error |
| Slowmode applies to bots without Bypass Slowmode | Ask for that permission in the setup docs |
| The channel deleted event is also sent when the bot can no longer see a channel, and just before a real deletion happens | Wait a few seconds, then ask Stoat for the channel. Only "not found" means it was deleted |
| All IDs are ULID strings | Store them as text, never integers |
| The ready event fires on every reconnect | Its handler must be safe to run many times |

## Commands

The default prefix is `s!`. Servers can change it, and mentioning the bot always works as a prefix.

| Command | Who | What it does |
|---|---|---|
| `suggest <text>` | Everyone | Posts a suggestion |
| `approve <sID> [reason]` | Staff | Approves a pending suggestion |
| `reject <sID> [reason]` | Staff | Rejects a pending suggestion |
| `note <sID> <text>` | Staff | Adds the staff note, or replaces it |
| `removenote <sID>` | Staff | Removes the staff note |
| `config` | Managers | Shows the current settings and any missing bot permissions |
| `config suggestions <channel>` | Managers | Sets where suggestions are posted. Required |
| `config approved <channel or off>` | Managers | Sets where approved suggestions go |
| `config rejected <channel or off>` | Managers | Sets where rejected suggestions go |
| `config prefix <prefix>` | Managers | Changes the prefix |
| `help` | Everyone | Lists commands, and links to the docs, support and source code. Includes the AI notice |

- **Staff** have Manage Messages, and **managers** have Manage Server. Both must be server-wide. Having it through one
  channel's settings isn't enough. The server owner always counts.
- Commands only work in servers, apart from `help`, which also works in DMs.
- Approved and rejected can use the same channel.
- A prefix can be up to 10 characters, without spaces or backticks.
- Channels can be given as a mention, an ID or a name. Only look in the current server, and ask for a mention if two
  channels share the name.
- Once a command succeeds and the bot has answered, delete the user's command message. If that fails, log it without the
  content and carry on. Leave the message if the command fails, so the user can fix it and try again. Skip this for
  `help`, whose answer stays too, and in DMs, as the bot can't delete other people's messages there.
- Log every command at debug with the user's ID and display name, the server ID, and the sID if there is one. For staff
  commands this records who approved, rejected or changed a note. Never log the text, reason or note.
- Delete the bot's own answers once there has been time to read them: after 30 seconds, or longer for long ones, at 10
  characters a second. Keep `help`, unexpected errors, as people need the reference to report them, and answers in DMs.
  Answers stay if the bot stops before deleting them.
- Answer with a normal message. A Stoat reply would point to the command message, which is about to be deleted.

**Replying instead of typing the sID:** staff can leave out the sID on `approve`, `reject`, `note` and `removenote` by
replying to the suggestion's card, such as `s!approve Great idea`.

- Look the card up by message ID and server. Both the original card and a result card count.
- Everything after the command is the reason or note, unless its first word is the sID of a suggestion in this server.
  If that is the same suggestion, leave the sID out of the text. If it is a different one, refuse and ask which they
  meant. Checking the format isn't enough, as ordinary words like `long-term` match it.
- A reply to anything else is ignored, so the sID is needed as usual. Refuse a reply to more than one card.

### Checking permissions first

One shared check runs before every command, so nothing is saved or posted if it fails. It checks the user's permissions,
then the bot's own. The bot's are worked out per channel from stoat.py's cache, so this normally makes no extra requests.
We do that sum ourselves, in the same order as Stoat's backend, as stoat.py [gets it wrong](#prototype-findings).
If the member has a role that isn't in the cache, fetch the server first, as stoat.py misses newly created roles.

| Command | What the bot needs |
|---|---|
| All | View channel and send messages, in the channel the command was used in |
| `suggest` | View channel, read message history, send messages, send embeds, react and manage messages, in the suggestions channel |
| `approve`, `reject` | View channel, read message history and manage messages, in the card's channel. View channel, send messages and send embeds, in the result channel if one is set, or in the card's channel if not |
| `note`, `removenote` | View channel, read message history, send messages and send embeds, in the current card's channel. Stoat needs the last two to edit a message |

- If something is missing, say which permission, in which channel, and that staff need to fix it. If the bot can't send
  messages in the channel the command was used in, it can't answer, so only log it.
- Replies are embeds. If the bot can't send embeds in that channel, it sends the same answer in plain text and asks for
  the permission. Plain text can ping people, so never put text from users in these replies.
- `config` and `help` only need the first row, so managers can always use them to find and fix the problem. `config`
  also says what each missing permission breaks.
- Being unable to delete the user's command message, or not having Bypass Slowmode, never stops a command.
- Use External Emojis is only needed for suggestions, reasons and notes with emoji from other servers. `config` lists it when
  it's missing, but no command checks it first.
- Permissions can change after the check, so still handle Stoat refusing a request.

## Suggestions

### States

```
pending ──> approved
        ──> rejected
        ──> deleted
```

Only a pending suggestion can change state. "Resolving" is a temporary claim on a pending suggestion, not a state.

### IDs

Users only ever see the sID, such as `a1b2-c3d4`. Call it the "suggestion ID" in anything they read. It is two groups of
four lowercase letters and digits, made with `fastnanoid`. It is unique across all servers, so retry if one is already
taken. Accept it in any case. Every lookup must match the server as well as the sID.

### Submitting

1. Check the suggestions channel is set and the text is within the limit.
2. If the message has an attachment, refuse and explain that images aren't supported.
3. Apply the cooldown: one suggestion per user per server every 60 seconds. Attempts that fail don't count. It is worked
   out from the saved suggestions, so a restart doesn't reset it.
4. Save the suggestion, post the card, then save the message ID. If posting fails or takes over 30 seconds, delete the row
   and tell the user. A crash in between can leave a row with no message ID, or a card the bot doesn't know about.
5. Don't send the suggestion ID in a separate message, as the card shows it. In the suggestions channel, the card is the
   only reply. Anywhere else, reply with a short confirmation and a link to the card.

If the suggestions channel isn't set or no longer exists, tell the user that staff need to fix the setup.

### The card

One embed with the author, suggestion, status, sID and note. Resolved cards add the decision, reason, up and down totals,
and approval percentage. Match v4's colours and wording where they do the same thing.

- Put the sID in the embed's title and the suggestion last. An unclosed code block, maths block or HTML comment swallows
  everything after it, so it could otherwise hide who sent the suggestion.
- Turn Markdown links such as `[text](address)` into `[text] (address)`, so the address always shows. The space stops
  Stoat from reading it as a link, however it is nested.
- Notes and reasons are public. The card names who approved or rejected the suggestion, and who wrote the note.
- Show people as `Name (<@ID>)`, like v4. Mentions in an embed don't ping. Escape Markdown in names.
- Save each person's ID and name when they act, and build the card from those, so editing it never fetches a user. Use
  their display name, or their username if they have none. The name isn't updated if they change it later.

### Text limits

A card holds everything in one message, so it all shares Stoat's 2,000 bytes:

| Part | Limit in UTF-8 bytes |
|---|---|
| Suggestion | 1,000 |
| Reason | 250 |
| Note | 250 |
| Everything else on the card, including up to three names | 500 |

Shorten each name to 40 bytes once escaped. Measure after links have been expanded. Tell the user how far over they are
rather than cutting text off. Keep the limits in one place, as self-hosted instances can set a different total.

## Votes

- Up and down only. The author can vote on their own suggestion, and the bot adds no reactions of its own.
- **Reactions are the only record until a suggestion is resolved.** There is no votes table.
- When someone votes, remove their opposite reaction. Don't fetch the message or load their old vote first.
- People can switch or remove their vote while the suggestion is pending.
- If someone still has both when it is resolved, both count. This only happens when the bot was offline.
- Count everyone apart from the bot itself. Don't check whether voters are still in the server.
- Approval is up ÷ (up + down). With no votes, show "No votes".
- Never sweep reactions on startup.

**Closing votes:** the buttons can't be removed from a message that stays in place. If someone votes on a suggestion that
is already resolved, remove that reaction. The saved totals never change.

The bot sees every reaction in every server. Check that the emoji is a vote emoji before touching the database, then look
the message up by its indexed ID.

## Resolving

Both `approve` and `reject` run these steps, and can be run again if the bot stops at any point. Nobody can see anything
until step 4, so only the claim is saved before then.

1. **Claim it.** In one conditional update, store the time, but only if the suggestion is pending and has no live claim.
   Claims expire after two minutes, which is longer than steps 2 to 4 can take.
2. **Fetch the message.** If it isn't found, mark the suggestion as deleted, tell staff and stop.
3. **Count the votes.**
4. **Publish the result.** With a channel set for that decision, post a new card there. Otherwise, edit the card in place.
5. **Save it all at once:** the state, reason, staff member's ID and name, vote totals and new message ID. Never count
   again after this.
6. **Clean up.** Delete the original if a new card was posted, or clear its reactions if it was edited.
7. **Mark it as finished, then DM the author.** Only the run that marks it sends the DM, so there is never a second one.
   If the bot stops in between, the author gets none.
8. **Confirm to staff** with a link to the card.

Rules for when it goes wrong:

- **Before step 5:** the suggestion is still pending. Release the claim, tell staff what to fix, and change nothing else.
  The next decision wins, even if it is the opposite one, and votes made in between count.
- **After step 5:** the published decision stands. Running either command again finishes the remaining steps with
  the stored decision, and tells staff what that was.
- **Once everything is finished:** the command says it is already resolved.
- **In step 2:** only "not found" means deleted. A timeout or permission error means try again.
- A crash between posting a card and saving its ID can cause a duplicate card. That is accepted.
- Never hold a database transaction open during a call to Stoat.

## Deleted messages

- When a pending suggestion's message is deleted, mark it as deleted. That includes bulk deletes and the channel itself
  being deleted.
- Ignore deletions of suggestions that are resolved or have a live claim, as the bot deletes messages itself.
- When a channel seems to be deleted, check with Stoat first, as the bot may only have lost access to it.
- If it happened while the bot was offline, `approve`, `reject`, `note` and `removenote` find out and mark it then.
- Deleted is final. The author isn't told, as it may have been removed for moderation.
- If a result card is deleted later, the suggestion keeps its decision.

## Notes

- One note per suggestion. Setting it again replaces it.
- Allowed on pending, approved and rejected suggestions. Update whichever card is current.
- If the card can't be updated, still save the note and tell staff.
- Setting the same text again keeps the original writer and sends no DM. It still updates the card, so staff can run the
  command again if that failed.
- On a pending suggestion, changing the note takes the same claim as resolving. Otherwise a slow note could put the
  pending card back over a result. Staff who try to do both at once are asked to try again.

## DMs to the author

| When | What it says |
|---|---|
| Approved or rejected | Decision, reason, vote totals, note |
| Note added or changed | The new note |
| Note removed | That the note was removed |

Every DM also has the suggestion, its sID and a link that jumps to its card. Link to the result card if there is one, as
the original has been deleted. The [text limits](#text-limits) leave enough room for all of it. Never name the staff
member in a DM. If a DM fails, log it without the content and carry on.

## Data

Two tables. All Stoat IDs are text, and all times are UTC with a time zone.

Every table has an auto-incrementing integer `id` as its primary key, and a separate business ID with a unique constraint.
Code looks rows up by the business ID. The integer is only for the database, such as foreign keys, and is never shown.
The unique constraint also gives the business ID its index, so it doesn't need another.

Every table also has "created at" and "updated at", which the database fills in.

**`server_config`**: ID (primary key), server ID (business ID, unique), prefix, suggestions channel, approved channel,
rejected channel, removed at.

**`suggestion`**

| Column | Notes |
|---|---|
| ID | Primary key |
| sID | Business ID, unique |
| Server ID, author ID, author name | |
| Note added by, note added by name, note added at | Replaced along with the note, and emptied when it is removed |
| Text, note, reason | Emptied 30 days after a suggestion is deleted |
| State | pending, approved, rejected or deleted |
| Channel ID, message ID | The original card. Message ID is unique |
| Result channel ID, result message ID | Only when a new card was posted. Message ID is unique |
| Up votes, down votes | Empty until counted |
| Claimed at | The claim, and later the time shown on the card |
| Resolved by, resolved by name | Saved with the result |
| Finished at | When the resolve was completed, just before the DM |
| Deleted at | |

### Keeping and deleting data

- **Deleted suggestions:** wipe the text, note, reason and all names after 30 days. Keep the sID, IDs and state.
- **Bot removed from a server:** set "removed at", then delete all of that server's data after 30 days. Clear it if the bot
  comes back. On ready, compare the server list with the table to catch changes that happened while offline.
- Before deleting a server's data, ask Stoat whether the bot is still in it. The list sent on ready leaves out any server
  that Stoat fails to read. Only "not found" means the bot has gone. For any other error, try again the next day.
- One daily task inside the bot does the 30 day clean up, in batches. It first runs when the bot starts, so data can be
  kept for up to a day longer.

## Architecture

```
Stoat ──> commands / events ──> services ──> models ──> Postgres
                                   │
                                   ├──> cache
                                   └──> platform ──> Stoat
```

`AGENTS.md` has the folder for each part.

- **Commands and events** parse input, check permissions, call one service and reply.
- **Services** hold all the logic and use SQLModel sessions directly. There is no repository layer. They never import
  stoat.py, and take plain constructor arguments.
- **Platform** wraps the stoat.py calls that services need, and turns its errors into ours: not found, forbidden, and
  temporarily unavailable.
- **Cache** holds server config after first use, behind a small async interface so that Redis could replace it. Store plain
  data, including "this server has no config", and clear it on change.
- **Command handling** uses stoat.py's own `stoat.ext.commands`, including its subcommands and permission checks.
- **linkd** injects into commands and events. The root context holds the settings, engine, cache and Stoat client. Each
  command or event gets its own context and database session, closed at the end. Closing never commits.
- **Database errors** can quote a whole row, including what people wrote. `bot/database.py` removes that before anything
  can log it.
- **Errors:** expected ones are custom exceptions, which one central handler turns into replies. Anything else gives the
  user a reference and a link to GitHub Issues, and the same reference is logged. The
  function that makes sIDs also makes references, so they look the same.

### Startup

1. Read the settings. Stop with a clear message if one is missing or invalid.
2. Set up logging, then telemetry if it is turned on.
3. Run migrations behind a Postgres advisory lock. Stop if they fail.
4. Connect to Stoat and start the daily clean up.

If the connection fails or Stoat stops answering pings, keep reconnecting. Only stop if Stoat rejects the token.

On a stop signal, finish the commands already running, then close the Stoat client and database.

### Settings

All are environment variables.

| Setting | Required | Default |
|---|---|---|
| `STOAT_BOT_TOKEN` | Yes | |
| `DATABASE_URL` | Yes | |
| `STOAT_API_URL`, `STOAT_WS_URL`, `STOAT_APP_URL` | No | stoat.chat's. Set both of the first two or neither. The bot won't start with only one, as its token could go to stoat.chat. The app address is for message links |
| `DEFAULT_PREFIX` | No | `s!` |
| `LOG_LEVEL` | No | `INFO`. Only affects stdout |
| `OTEL_ENABLED` | No | `false` |

With telemetry on, use OpenTelemetry's own standard variables for the rest, such as `OTEL_EXPORTER_OTLP_ENDPOINT`.

`.env.example` lists every setting with its default and a short comment. Update it whenever a setting changes, and never
put a real secret in it.

**Log levels:** with telemetry on, the bot's own logs (`bot.*`) always go to Grafana from debug up, whatever `LOG_LEVEL`
is. Libraries only log from info up, to both places, as their debug logs are noisy and could include message content.

Warnings are for problems the maintainer can act on. If a server hasn't given the bot a permission, or a command is
refused for an expected reason, log it at debug.

**Log details:** everything logged during a command or event also says which one it was, with the server, channel, message
and user IDs that Stoat gave, plus the suggestion and author IDs once known. On stdout they are at the end of the line. In
Grafana each is its own field.

**Traces and metrics:** each command, event and clean up run gets one span, one duration and, if it fails unexpectedly, a
failure count. Spans say what type of error it was, but not its message, as that could hold what someone wrote. The full
error is in the logs, which carry the same trace ID. Subcommands go by their full name, such as `config prefix`.

A vote's span says which server it was in, who voted and which way. It leaves out the last two if the suggestion is
already resolved. Reactions on messages that aren't suggestions are looked up, then left out of traces and metrics. So are
deleted messages and channels, unless a pending suggestion was in them. If the lookup fails, the failure is recorded
without the user's ID.

## Stack

These are all approved. Ask before adding anything else, including for settings.

| For | Use |
|---|---|
| Language | Python 3.12, the newest version stoat.py lists. CI also tries newer ones, without blocking |
| Stoat | stoat.py from GitHub, pinned to `7dff8842085861d88e1e9461a929ea3c03536fc8` |
| Database | Postgres, SQLModel, asyncpg and Alembic |
| Dependency injection | linkd, pinned to 0.6.x |
| IDs | fastnanoid |
| Logs, traces, metrics and errors | Built in `logging`, and OpenTelemetry to Grafana Cloud |
| Tools | uv, Ruff, ty and pytest with an async plugin |
| Website | Starlight, in `docs/`, built as a static site. The landing page is there too |

PyPI's latest stoat.py is 1.2.1, from November 2025, which is why it comes from GitHub. The Docker build therefore needs
Git, but the final image doesn't.

## Releases and security

- **Licence:** AGPL-3.0, like v4. `help` links to the source code.
- **CI on pull requests:** Ruff, ty, tests against a real Postgres, a vulnerability scan and a Docker build. Changes to
  `docs/` alone only build the docs.
- **Release:** a tag on `main`, such as `v1.0.0`, runs the same checks again. If they pass, it builds, signs and publishes
  an x86 image to GitHub's registry. It is signed with GitHub's attestations, so there is no key to look after. To check
  an image, run
  `gh attestation verify oci://ghcr.io/suggestionsbot/stoat:latest --repo suggestionsbot/stoat`.
- **Docs hosting:** the site must also deploy from Cloudflare Pages without changes. Keep it fully static, with no server
  code or Cloudflare adapter, so Pages only needs `docs` as the root directory, the build command and `dist` as the
  output. Pin the Node version in `docs/`, as Pages reads it from there.
- **Website analytics:** Plausible, on the maintainer's own server. Only Cloudflare Pages builds of `main` include it, so
  previews and other people's builds aren't counted.
- **Self-hosting:** `compose.yaml` runs the released image and Postgres. `compose.dev.yaml` builds the bot from source and
  opens the database to the tests. The container doesn't run as root.
- **Repo settings, for the maintainer:** protect `main`, and turn on secret scanning, dependency update pull requests and
  private vulnerability reports.
- **`SECURITY.md`:** copy v4's, change the branch to `main`, and say that self-hosters must update to get fixes.
- **Support:** GitHub Issues for bugs and Discussions for questions. The maintainer isn't on Stoat often.
- **AI notice** for the README and docs: "This bot is an experiment in AI-assisted development. AI writes much of
  the code, and a human supervises it. Suggestions for Discord is a separate project."

The bot needs these permissions: view channel, read message history, send messages, send embeds, react, manage messages,
bypass slowmode and use external emojis.

## Build order

Each step is its own pull request. Stop for review after each one.

1. **Voting prototype.** A throwaway script, not merged. Answer the questions below and update this file with what you
   find. If voting feels wrong, stop there.
2. **Foundations.** Project setup, settings, logging, errors, database, first migration, Docker, Compose and CI. *Done
   when* the bot connects to Stoat from Compose with an empty database, and answers `help`.
3. **Config.** The config commands, permission checks and cache. *Done when* a manager can set the bot up and nobody else
   can.
4. **Submitting and voting.** *Done when* a vote the other way replaces the first, and mentions in a suggestion ping
   nobody.
5. **Resolving.** *Done when* tests cut it off after every step, run it again, and always end in the right place.
6. **Notes, DMs and deleted messages.**
7. **Data clean up.** The daily task that does the 30 day clean up.
8. **Telemetry and release.** OpenTelemetry, signed images and the website, which has a landing page and the docs.

Until the first release, keep a single migration and regenerate it as the tables change.

### Prototype findings

We tested these on stoat.chat on 25 December 2026, and the maintainer signed off step 1 the same day. The bot ran the
tests alone unless it says otherwise.

- **The 2,000 limit is bytes.** 500 emoji (2,000 bytes) were accepted and 501 (2,004) refused. Content and embeds share
  it: 1,000 + 1,000 was accepted and 1,000 + 1,001 refused.
- **Mentions in an embed don't ping**, while the same one in content does. Confirmed by the maintainer.
- **Other emoji are refused** on a card with restricted reactions.
- **Vote buttons survive an edit.**
- **Removing someone's reaction without Manage Messages** gives 403, even if they never reacted. Votes still arrive, so
  without it people can hold both votes. `config` must show it as missing.
- **Removing the opposite vote works**, and took about 330ms from the maintainer's PC. So does removing a vote from a
  resolved suggestion. The bot tested this by voting as itself, one vote at a time.
- **Message links** are `<app address>/server/<server>/channel/<channel>/<message>`, from the web app's own "copy link"
  code. The maintainer confirmed it opens the message on stoat.chat. The API's root address also returns the app address.
- **Being kicked** should send `ServerMemberLeave` with the bot's own ID, according to the backend's source. We haven't
  seen it live.
- **stoat.py doesn't retry if the connection closes during login.** `Reconnect` escapes `start()` and ends the client.
  The bot must catch it and connect again. We only saw it on the maintainer's PC, where IPv6 connections to Stoat drop.
- **stoat.py doesn't notice a dead connection.** It sends pings but never checks for a missing reply. With IPv6 dropping,
  the bot looked online but missed commands for up to 54 seconds, then reconnected. It misses votes too.
- **stoat.py misses roles created while it is connected.** Handling the event raised a `KeyError`, so the role never
  reached the cache. Permissions worked out from the cache are then wrong until the bot reconnects.

Found while building step 3:

- **stoat.py gets channel permissions wrong.** It leaves out what a role allows across the whole server. In the test
  server it said the bot was missing Manage Messages, which its role grants. Server-wide permissions are right.
- **stoat.py keeps applying a timeout after it has ended**, so a manager who was once timed out would lose access to
  `config`. We ignore timeouts, as Stoat already stops people from sending messages during one.
- **stoat.py's channel converter looks up names in every server** the bot is in, so we look channels up ourselves.

### Questions still open

- Do the vote buttons work well on desktop and mobile, as well as the web?
- Does voting hold up when many people vote at once?
- Does the message link work on a self-hosted instance?
- Does the kick event arrive as expected?
