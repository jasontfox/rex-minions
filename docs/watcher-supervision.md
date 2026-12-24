# Start the helper on first demand

[Increment 2](../WATCHER-THEME.md) builds on v0.6.0 source selection.
One plugin instance serves one account and one managed destination.
Keep the three Lua files and co-installed Python reader. Use the existing
server-side resolver for the absolute interpreter and helper at every
attempt. Launch with rex.exec.start({python, "-B", helper, "--directory",
directory}, {stdout=false, stderr=false}) using only the validated home
to build directory. Inherit server Codex settings. Never use a shell,
block input as arguments, detachment, a terminal or a service manager.

## Lifetime

* In minions.lua keep a module-local set keyed by unique block lifetime
  tokens. Register managed blocks on create even when prerequisites are
  missing. Remove prior tokens on repeated create, unregister once on
  close, never on hide, redraw or disconnect. No handles or tokens in
  saved state. External blocks never register or affect the supervisor.
* First demand schedules a short global rex.after timer. At most one
  current scheduled launch or monitor and one owned process. Invalidate
  stale timers with identity checks. Recheck demand before starting.
  Use the global callback for start and wait, leaving panel methods,
  polling and picker responsive. API 65 cannot yield inside pcall. While
  handle:running() is true, use rex.sleep(0.25) outside pcall in the
  owning callback, then collect the ready result with protected wait.
  Disposable tests verified this preserves numeric exit codes. Always clear
  the matching handle on confirmed exit. If wait raises, terminate and
  reap the owned process before replacement. Rex owns callback cleanup
  on plugin exit. Use the existing file lock across processes.
* On last close invalidate pending work, clear diagnostics and backoff,
  and kill only the owned handle. Retain ownership through wait. If a
  panel reopens during shutdown, start promptly after completion. Each
  completion checks current demand. No PID lookup, external signals or
  process state on disk.

## Contention and recovery

Change watch.py to translate EAGAIN/EWOULDBLOCK or EACCES only at the
nonblocking flock call into a distinct busy exception caught before the
generic handler in main. Return 75 there only. Preserve generic messages
and exit 1 for directory, open, permission and other ordinary errors.
Test each classification. Install Lua and helper together.

Rex 1.1.0-preview.3 API 65 is the minimum and tested target. As verified
in a disposable plugin, handle:wait() returns a table with numeric code.
If the returned result lacks a numeric code, never infer contention.
Show a fixed Rex compatibility hint and suspend automatic attempts until
last close or plugin restart. Handle intentional stops before decoding. A killed child reports numeric -1 and is retryable.

After 75 sample the feed mtime via protected rex.fs.stat
every two seconds. Establish a baseline at contention. Advancing mtime
on regular files indicates ongoing publication, even during SQLite
errors. Suppress launches while advancing. If missing or unchanged for
six seconds retry with backoff. An unproductive lock holder can cause
only bounded probes. Trust data for display solely via activity.read.

Retry missing prerequisites, failed starts, unexpected exits and
unproductive contention at 1, 2, 4, 8, 16 then 30 seconds maximum between
attempts after detecting failure. Reset on sustained operation (at
least ten seconds alive for an owned child, or advancing publication
for a manual writer). An active child handles database loss itself.
Keep normal healthy and stale views, including trusted rows. Where no
usable data exists show fixed short startup, installation or retry hints.
Once a running helper has had time to sample, preserve normal feed error
diagnostics. Never render paths, process output or exception details.

Exercise every evidence row and completion check in the theme on
disposable Rex servers. Include healthy and error-only manual writers,
takeover, invalid permissions and recovery. No live migration.
