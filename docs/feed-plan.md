# Shared feed implementation plan

Requires v0.1.0, the successful preview.3 probe, and the exact version 1
wire format, error rules and CLI in [feed.md](feed.md). Four parallel
owners work on feature/activity-feed. No external dependencies.

1. Reader builder owns watch.py and README.md. Implement the specified
   CLI, connections, schema checks, query, ancestry, publication and
   lifecycle. Document private setup, shutdown, limits and recovery.
   Use the supplied monitor as research. Test a missing store with --once.
2. Lua builder owns activity.lua. Return a module with read(path, previous,
   now) accepting nil previous and integer epoch now. Return a new view
   with status (ok, stale or error), sample, recent and quiet counts,
   and sorted rows carrying wire fields plus short, group (session alias
   or ?), age (integer seconds or nil), active (boolean), phase (0–3).
   For degraded states counts are zero, active is false and prior rows
   remain. Ensure aliases fit four cells. Use protected reads outside draw.
3. Python tester owns tests/test_watch.py. Exercise the CLI through
   subprocesses using temporary Codex-shaped SQLite fixtures. Cover
   THEME section 2 including permissions, privacy, locks, WAL, replacement,
   late commits, writer exclusion and 872-thread measurement. Use bounded
   polling and always terminate children. Report the measured time.
4. Rex tester owns tests/feed.sh and tests/feed.lua. Use an isolated
   server with temporary HOME, private socket, cleanup trap and explicit
   targets. Use two test blocks reading one fixture file. Assert the Lua
   interface from step 2, 60/61 and 5/6 boundaries, future clock, duplicate
   rows, malformed input, errors, stale retention, aliases, phases and
   empty recovery. Also consume a real --once success from a synthetic DB.

Testers can build fixtures immediately. Run combined tests after both
builders push. Commit only assigned paths. Workers verify remote SHAs.
The delivery worker runs python3 -B -m unittest discover -s tests and
sh tests/feed.sh on Linux with Python 3.10+ and Rex preview.3. Require
all assertions and cleanup to pass, return failures to their owners,
then publish v0.2.0 from the verified integration merge. See feed.md
for rollback. No deployment to active servers.

The Rex tester creates and removes $temporary_directory/activity.json in
tests/feed.sh. Explicitly run two reader instances on the same disposable
server against that file and assert identical results. Implement and assert
recent-first ordering, then full thread ID within groups, and whole-sample
rejection on duplicate thread keys with previous rows preserved.
The coordinator assigns a fifth worker, Release, after the four owners
finish. Release owns combined verification, THEME.md and delivery.
