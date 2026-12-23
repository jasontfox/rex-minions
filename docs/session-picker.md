# Session picker design

Implement [increment 1](../NEXT-THEME.md) including its interaction, privacy,
layout and acceptance requirements. Keep the three Lua files and existing
one-second publisher and reader cadence. No runtime status inference.

## Publisher contract

Preserve every v1 row and count. On healthy snapshots add feed (a stable
opaque hex digest of canonical home and output directory) and sessions,
an array of {id, name, at, outcome}. IDs use the existing identifier rules.
Choose a safe root nickname then role then Main, breaking multiple-root ties
by root ID. Use Unix seconds and outcomes open, completed, interrupted,
failed or seen. Open rows remain authoritative for membership, counts and
age. Resolve with existing ancestry and include only confirmed groups.
Unknown membership goes to a separate Unassigned choice in Lua.

The installed state_5 threads.archived flag and thread_history_1
thread_turns.completed_at seconds support recent history. Group latest
terminal observations across nonarchived threads with nonarchived roots,
excluding open sessions. Use latest item completion or turn start for
missing completion (seen), break ties by thread and turn ID. Keep the
newest 20 within 86400 seconds, expiring at equality on each poll.
Cache header lookups and reuse data_version invalidation. Missing optional
columns disable recent history. Trim oldest recent first, then open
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
