# Supervision work for v0.7.0

After [design](watcher-supervision.md) review, build in parallel on
feature/watcher-supervision. Use the API 65 Lab with private homes,
synthetic databases and disposable servers only. No new dependencies.

1. Lua builder owns minions.lua and panel.lua plus tests/default_smoke.py.
   Implement all design states, including the unknown result guard, timer
   invalidation, protected wait, repeat create and last-close handling.
   Adapt the packaging tests for intentional managed launches. Keep marker
   assertions on load, config, invalid inputs, external paths and missing
   prerequisites. Preserve manual healthy and stale views. Coordinate
   fixed hint text with lifecycle tester. Run default and block smoke.
2. Python builder owns watch.py, tests/test_watch.py, README.md and
   example/init.lua. Implement the narrow 75 mapping and exercise real
   contention and each documented errno, unrelated lock errors, directory
   and open failures, release and reacquisition. Run unit tests. Document
   co-installation, no-options startup, controls, lifecycle, troubleshooting,
   safe manual coexistence and rollback. No live migration.
3. Lifecycle tester owns tests/lifecycle_smoke.py. Exercise every evidence
   row and completion check in WATCHER-THEME.md increment 2, including
   simultaneous panels across sessions, hidden or disconnected demand,
   picker, advancing snapshots, rapid reopen during shutdown, crash,
   plugin kill, reload with and without changes, plugin restart, server
   stop, last close and cleanup. Track disposable children and launch
   counts by unique paths and PIDs, check for duplicates, zombies and
   orphans. Verify manual writer survival, no repeated launches through
   healthy and error publications beyond six seconds, takeover after exit,
   missing files and unsafe directory recovery, SQLite loss and recovery
   without replacement. Use isolated probes or accelerated test-only
   timers to check the bounded retry sequence and reset, unknown wait
   result and stale callback suppression. Run against both builders' work.

Delivery waits for all three tracks. Update theme status and run
python3 -B -m unittest discover -s tests, sh tests/feed.sh, sh tests/block.sh
and tests/{picker,default,lifecycle}_smoke.py individually with python3 -B.
Verify git diff --check and remote head. One PR to main, satisfy checks,
verify merge tree and remote before annotated v0.7.0 tag and GitHub release.
Compare downloaded source to the tag and exercise lifecycle from that copy.
Keep production unchanged. Docker delivery depends on this release.
