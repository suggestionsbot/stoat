# Suggestions for Stoat: design

This is the design for a suggestions bot for [Stoat](https://stoat.chat) (formerly Revolt). Read it with `AGENTS.md`,
which covers how to work in this repo. If the two disagree, stop and ask the maintainer.

Nothing is built yet. Start with [Build order](#build-order).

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
(`7dff8842`, version 1.3.0a). None of it has been tested against a live server yet.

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
| `deletedata` | Everyone | Deletes the user's own data, after they confirm |
| `help` | Everyone | Lists commands, and links to the docs, support and source code. Includes the AI notice |
| `block` / `unblock` `<user or server> <ID>` | Bot owner | Stops a user or server from using the bot |

- **Staff** have Manage Messages, and **managers** have Manage Server. Both must be server-wide. Having it through one
  channel's settings isn't enough. The server owner always counts.
- **Bot owner** is the Stoat user ID in the settings. With none set, the block commands don't exist.
- Commands only work in servers, apart from `help` and `deletedata`, which also work in DMs.
- Approved and rejected can use the same channel.

## Suggestions

### States

```
pending ──> approved
        ──> rejected
        ──> deleted
```

Only a pending suggestion can change state. "Resolving" is a temporary claim on a pending suggestion, not a state.

### IDs

Users only ever see the sID, such as `a1b2c-3d4e5`. It has the same format as v4: two groups of five lowercase letters
and digits, made with `fastnanoid`. It is unique across all servers, so retry if one is already taken. Accept it in any
case. Every lookup must match the server as well as the sID.

### Submitting

1. Check the user and server aren't blocked, the suggestions channel is set, and the text is within the limit.
2. If the message has an attachment, refuse and explain that images aren't supported.
3. Apply the cooldown: one suggestion per user per server every 60 seconds. Attempts that fail don't count.
4. Save the suggestion, post the card, then save the message ID. If posting fails, delete the row and tell the user.
5. Confirm in the channel with a link, then delete the user's command message. Carry on if that delete isn't allowed.

If the suggestions channel is missing or the bot can't post there, tell the user that staff need to fix the setup.

### The card

One embed with the author, suggestion, status, sID and note. Resolved cards add the decision, reason, up and down totals,
and approval percentage. Match v4's colours and wording where they do the same thing.

- Turn Markdown links such as `[text](address)` into `text (address)`, so the address always shows.
- Notes and reasons are public and don't name the staff member.

### Text limits

A card holds everything in one message, so it all shares Stoat's 2,000 bytes:

| Part | Limit in UTF-8 bytes |
|---|---|
| Suggestion | 1,200 |
| Reason | 300 |
| Note | 300 |
| Everything else on the card | 200 |

Measure after links have been expanded. Tell the user how far over they are rather than cutting text off. Keep the limits
in one place, as self-hosted instances can set a different total.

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

Both `approve` and `reject` run these steps. Save progress after each one, so that running the command again carries on
from where it stopped.

1. **Claim it.** In one conditional update, store the decision, reason, staff member and time, but only if the suggestion
   is pending and has no live claim. Claims expire after two minutes.
2. **Fetch the message.** If it isn't found, mark the suggestion as deleted, tell staff and stop.
3. **Count the votes** and save the totals. Never count again once they are saved.
4. **Publish the result.** With a channel set for that decision, post a new card there and save its message ID. Otherwise,
   edit the card in place.
5. **Set the state** to approved or rejected, and confirm to staff.
6. **Clean up.** Delete the original if a new card was posted, or clear its reactions if it was edited.
7. **DM the author,** record that it was tried, and mark the resolve as finished.

Rules for when it goes wrong:

- **Before step 4 finishes:** the suggestion is still pending. Release the claim, tell staff what to fix, and change
  nothing else. The next decision wins, even if it is the opposite one.
- **After step 4 finishes:** the published decision stands. Running either command again finishes the remaining steps with
  the stored decision, and tells staff what that was.
- **Once everything is finished:** the command says it is already resolved.
- **In step 2:** only "not found" means deleted. A timeout or permission error means try again.
- A crash between posting a card and saving its ID can cause a duplicate card. That is accepted.
- Never hold a database transaction open during a call to Stoat.

## Deleted messages

- When a pending suggestion's message is deleted, mark it as deleted. That includes bulk deletes and the channel itself
  being deleted.
- Ignore deletions of suggestions that are resolved or have a live claim, as the bot deletes messages itself.
- If it happened while the bot was offline, `approve`, `reject`, `note` and `removenote` find out and mark it then.
- Deleted is final. The author isn't told, as it may have been removed for moderation.
- If a result card is deleted later, the suggestion keeps its decision.

## Notes

- One note per suggestion. Setting it again replaces it.
- Allowed on pending, approved and rejected suggestions. Update whichever card is current.
- If the card can't be updated, still save the note and tell staff.
- Setting the same text again does nothing.

## DMs to the author

| When | What it says |
|---|---|
| Approved or rejected | Decision, reason, vote totals, note |
| Note added or changed | The new note |
| Note removed | That the note was removed |

Every DM also has the suggestion, its sID and a link. If it doesn't all fit, shorten the suggestion, as the link has the
rest. Never name the staff member. If a DM fails, log it without the content and carry on.

## Data

Three tables. All Stoat IDs are text, and all times are UTC with a time zone.

**`server_config`**: server ID (primary key), prefix, suggestions channel, approved channel, rejected channel, removed at.

**`suggestion`**

| Column | Notes |
|---|---|
| ID | Internal primary key |
| sID | Unique |
| Server ID, author ID | Author ID is empty after `deletedata` |
| Text, note, reason | Text can be empty after a wipe |
| State | pending, approved, rejected or deleted |
| Channel ID, message ID | The original card. Message ID is unique |
| Result channel ID, result message ID | Only when a new card was posted |
| Up votes, down votes | Empty until counted |
| Decision, resolved by, claimed at | The claim |
| Published at, DM tried at, finished at | Resolve progress |
| Created at, deleted at | |

**`blocked`**: kind (user or server), Stoat ID, created at. Kind and ID together are unique.

### Keeping and deleting data

- **Deleted suggestions:** wipe the text, note and reason after 30 days. Keep the sID, author ID and state.
- **Bot removed from a server:** set "removed at", then delete all of that server's data after 30 days. Clear it if the bot
  comes back. On ready, compare the server list with the table to catch removals that happened while offline.
- **`deletedata`:** covers every server on this Stoat instance. Pending suggestions are deleted along with their messages.
  On resolved ones, wipe the text, note, reason and author ID, and edit the card to say the content was removed. Decisions
  and vote totals stay. Work in batches, and make it safe to run again. It must not lift a block.
- One daily task inside the bot does the 30 day clean up, in batches.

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
- **linkd** injects into commands and events. The root context holds the settings, engine, cache and Stoat client. Each
  command or event gets its own context and database session, closed at the end. Closing never commits.
- **Errors:** expected ones are custom exceptions, which one central handler turns into replies. Anything else gives the
  user a reference and a link to GitHub Issues, and the same reference is logged.

### Startup

1. Read the settings. Stop with a clear message if one is missing or invalid.
2. Set up logging, then telemetry if it is turned on.
3. Run migrations behind a Postgres advisory lock. Stop if they fail.
4. Connect to Stoat and start the daily clean up.

On a stop signal, finish the commands already running, then close the Stoat client and database.

### Settings

All are environment variables.

| Setting | Required | Default |
|---|---|---|
| `STOAT_BOT_TOKEN` | Yes | |
| `DATABASE_URL` | Yes | |
| `STOAT_API_URL`, `STOAT_WS_URL`, `STOAT_APP_URL` | No | stoat.chat's. The app address is for message links |
| `BOT_OWNER_ID` | No | None, which turns off the block commands |
| `DEFAULT_PREFIX` | No | `s!` |
| `LOG_LEVEL` | No | `INFO` |
| `OTEL_ENABLED` | No | `false` |

With telemetry on, use OpenTelemetry's own standard variables for the rest.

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
| Docs | Starlight, in `docs/` |

PyPI's latest stoat.py is 1.2.1, from November 2025, which is why it comes from GitHub. The Docker build therefore needs
Git, but the final image doesn't.

## Releases and security

- **Licence:** AGPL-3.0, like v4. `help` links to the source code.
- **CI on pull requests:** Ruff, ty, tests against a real Postgres, a vulnerability scan and a Docker build. Changes to
  `docs/` alone only build the docs.
- **Release:** a tag on `main` builds, signs and publishes an x86 image to GitHub's registry. Docs publish from `main`.
- **Self-hosting:** a Compose file with the bot and Postgres. The container doesn't run as root.
- **Repo settings, for the maintainer:** protect `main`, and turn on secret scanning, dependency update pull requests and
  private vulnerability reports.
- **`SECURITY.md`:** copy v4's, change the branch to `main`, and say that self-hosters must update to get fixes.
- **Support:** GitHub Issues for bugs and Discussions for questions. The maintainer isn't on Stoat often.
- **AI notice** for the README, docs and `help`: "This bot is an experiment in AI-assisted development. AI writes much of
  the code, and a human supervises it. Suggestions for Discord is a separate project."

The bot needs these permissions: view channel, read message history, send messages, send embeds, react, manage messages and
bypass slowmode.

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
7. **Data and abuse.** `deletedata`, the 30 day clean up and the block commands.
8. **Telemetry and release.** OpenTelemetry, signed images and the docs site's framework. The maintainer writes the docs.

Until the first release, keep a single migration and regenerate it as the tables change.

### Questions for the prototype

- Do the vote buttons work well on web, desktop and mobile, including after the reactions are cleared?
- Does removing the opposite vote feel instant, and does it hold up when many people vote at once?
- Is the 2,000 limit really bytes on stoat.chat? Try a message full of emoji.
- Do mentions in an embed really ping nobody?
- What is the right link to a message, on stoat.chat and on a self-hosted instance?
- Which event arrives when the bot is kicked from a server?
- Does stoat.py work out server-wide permissions correctly when a channel's settings differ?
