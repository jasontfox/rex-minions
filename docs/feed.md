# Local Codex feed

One foreground Python 3.10+ watcher on the Rex host provides every local
session to any number of native panels. Start it as the Rex user with
python3 watch.py --directory /absolute/private/directory. Use a distinct
directory per home. CLI --home and --db-dir override CODEX_HOME and
CODEX_SQLITE_HOME, respectively. Defaults are ~/.codex and the chosen
home. Ctrl-C stops it. One-shot --once writes one sample and exits
nonzero on failure. POSIX only. No network, terminal hooks or Codex writes.

## Snapshot version 1

Atomically replace activity.json from a 0600 temporary sibling in the
dedicated 0700 directory. Create if absent. Reject symlinks at the
directory leaf, foreign ownership and permissive modes. Trust the user's
parent directories. Hold a nonblocking exclusive POSIX lock for the
writer lifetime. Readers never lock. Limit encoded snapshots to 1 MiB.
Publish a failure instead of truncating rows. Readers use only a trusted
absolute path. Treat the host user and local Codex files as trusted.
Anyone viewing a pane sees agent metadata.

Example with illustrative IDs and Unix seconds.

```json
{"version":1,"sample":100,"health":"ok","count":1,"rows":[
  {"thread":"aa01","turn":"bb01","session":"aa01","certain":true,
   "name":"Main","item":"Turn start","at":98}
]}
```

Use ASCII identifiers of 1–128 letters, digits, underscores or hyphens.
Use an empty session and certain=false for unknown ancestry. A provisional
root can carry a session with certain=false. For the name, use the final
segment of a Codex delegation path under `/root/`, with each segment
matching the ASCII identifier rule. Clip the segment to 16 characters.
Skip leading separators if the clipped prefix would contain only separators.
Treat agent, worker, default, subagent and unknown (case-insensitive)
and segments made entirely of underscores and hyphens as missing. Fall
back to a role of 1–16 ASCII identifier characters with at least one
letter or digit, then Main for a
confirmed root or Agent otherwise. Both delegation path and role
columns are optional. Legacy snapshots can carry nicknames. Item is one
of Turn start, Command,
Message, File change, Tool or Other. Allowlist known item types. Never
forward free text. Use at=0 for unknown time. All numbers are nonnegative
safe integers. count is the exact dense row count, needed because Lua
decoders may represent empty arrays and objects alike. No nulls.
On failure emit health="error", last successful sample time (0 if none),
count=0 and empty rows. Never include exception text or private paths.

## Optional session metadata

Starting with v0.4.0, a healthy snapshot can include `feed`, an opaque,
stable 64-character lowercase hexadecimal identity for the resolved Codex
home, database directory and feed directory. It can also include `sessions`,
an array of `{id, name, at, outcome}` records that use the existing ID,
label and timestamp rules. The session name comes from the confirmed root's
delegation path or role, with Main as the final fallback. Outcomes are
`open`, `completed`, `interrupted`,
`failed` and `seen`. The authoritative open rows provide membership and
counts. Recent entries cover up to 20 non-archived sessions observed in the
last 24 hours and exclude sessions already open. `seen` indicates an
observation without a recorded completion time.

The 1 MiB limit prioritizes open rows. The writer drops oldest recent
entries first, then open metadata as needed. It can omit the extensions
when space or history schema support is limited. v0.3.0 readers accept the
same v1 rows. v0.4.0 panels can pick open sessions from older feeds and
display “Recent unavailable”.

## Observation and reconciliation

Use the query order and safeguards in THEME.md section 2. Load all latest
open turns without any session filter. Include state orphans. Resolve
headers only for relevant roots, cache validated matches by ID and path
and invalidate on database replacement. Treat cycles, malformed headers
and missing parents as uncertain. Never infer Guardian links by vote.
Use the highest item ordinal, even with overlapping events. Ignore
uncompleted item timestamps in favor of turn start. Never expose item JSON.

Check file identity before every poll. Reopen both connections after
replacement or failed reads, clear caches and retry once per second with
a short SQLite busy timeout. Recompute on changed data versions and at
least every 30 seconds for late headers. Publish sample time from the
beginning of each successful poll even if unchanged. Independent commits
can cause transient mismatches that reconcile on the next poll.

The Lua reader validates the whole envelope and unique thread keys before
replacing its in-memory snapshot. Invalid, error, missing, future or
older-than-five-second samples suppress animation and counts and retain
only previously accepted rows. Fresh empty arrays clear. At age 0–60
seconds inclusive an open row is recent. Zero timestamp, future activity
relative to sample and older evidence stay quiet. Sort recent first then
by full thread ID. Stable phases use the thread ID. Use short distinct
aliases across thread and session IDs, never as keys. Recompute ages on
each tick. Timers and drawing belong to the next increment.

## Verification and recovery

Exercise the section 2 matrix in THEME.md with synthetic databases,
including 872 threads. Test two readers and malformed/error recovery
against a disposable Rex server. Record timings and supported Rex version.
On incompatible schemas stop animation and retry without migrations.
To roll back, stop the writer and return to the previous release. No
persistent Codex configuration changes are needed.

A disposable preview.3 probe confirmed adjacent require, os.time(),
rex.fs.read and rex.json.decode inside the plugin and cache access in
an after callback. Handle nil plus an error as well as thrown errors.
The application cap is lower than the observed 64 MiB file-read limit.
