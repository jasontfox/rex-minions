# Session picker design

Implement [increment 1](../NEXT-THEME.md) including its interaction, privacy,
layout and acceptance requirements. Keep the three Lua files and existing
one-second publisher and reader cadence. No runtime status inference.

## Publisher contract

Preserve every v1 row and count. On healthy snapshots add feed (a stable
64-character lowercase SHA-256 hex digest of resolved home, database and output directory paths encoded using os.fsencode and separated by NUL bytes) and sessions,
an array of {id, name, at, outcome}. IDs use the existing identifier rules.
Choose a safe root nickname then role then Main, breaking multiple-root ties
by root ID. Use Unix seconds and outcomes open, completed, interrupted,
failed or seen. Open rows remain authoritative for membership, counts and
age. Resolve with existing ancestry and include only confirmed groups.
Unknown membership goes to a separate Unassigned choice in Lua.

In the installed Codex 0.180.0 schema, the state_5.sqlite threads.archived flag and thread_history_1.sqlite
thread_turns.completed_at seconds support recent history. Group latest
terminal observations across nonarchived threads with nonarchived roots,
excluding open sessions. Use latest item completion or turn start for
missing completion (seen), break ties by thread and turn ID. Keep the
newest 20 within 86400 seconds, expiring at equality on each poll.
Cache header lookups and reuse data_version invalidation. Missing either of these optional
columns disables recent history. Trim oldest recent first, then open
metadata, then optional fields to preserve the existing byte limit.
An incomplete recent index can signal unavailable by omitting sessions.
Existing open-row overflow still uses the error envelope.

## Reader and block

Validate optional metadata separately with the same label, time and ID
bounds as rows and unique IDs and enumerated outcomes. Ignore invalid
extensions. Derive choices from all trusted rows plus matching metadata,
falling back to safe row labels for old feeds. Use distinct four-character
aliases with deterministic collision resolution. Search literal ASCII
ID and label fragments case-insensitively. Cache only transient picker
state. Keep the current ID through refresh, requiring a new explicit move
if the highlighted choice disappears before Enter. A query edit resets
to the first match. Escape discards edits.

Persist kind (all, session, unassigned), full ID, configured path and last
valid feed token per block. Bind on first healthy token and reset to All
only on a path change, a confirmed different token or explicit user action.
Missing metadata never erases a token. Filter before recomputing counts
and scrolling. Preserve the unfiltered trusted snapshot for stale recovery.
Show warning and scope together, even when no rows match. Retain the
selected ID through expiry and reload. All restores v0.3 behavior.
Rollback by restoring the prior Lua files and watcher independently.

Press s for All sessions, Open and Recent in that order. Start on
the selected scope. Show alias, label, age and open count or outcome.
Use arrows to scroll, type to search, Backspace to edit and Enter to
apply. In the main view a restores All. At 24×6 reserve one line each
for scope, search, two individual choices, position and keys. Below
either minimum preserve the resize hint.

## Display rules

Order live (future evidence only), recorded open and recent groups by
descending observation time within each group, then ascending full ID.
Show seen as Last seen using the latest observed item completion, falling
back to turn start only if that is the only observation. Show filtered
counts and “Session unavailable · a all” for an expired selection. Keep
open-only selection with “Recent unavailable” on feeds without sessions.
Only allow validated agent_nickname and agent_role labels or fixed
fallbacks. Never guess a session for uncertain rows, even on an ID match.
