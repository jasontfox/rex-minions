# Deliver the session picker

The [design](session-picker.md) and [increment 1 acceptance checks](../NEXT-THEME.md)
are normative. Start after both design and plan pass review. Use the same
feature/session-picker branch. Stage only assigned files and serialize
commits, pushes and remote SHA checks. Keep the production install untouched.

## Parallel work

1. Publisher builder owns watch.py and tests/test_watch.py. Extend Store
   and encoding with the reviewed optional fields. Restrict recent SQL
   candidates by time before ancestry work. Preserve legacy schemas and
   error envelopes. Test 21 sessions, timestamp fallback, all outcomes,
   archive, expiry without writes, descendant grouping, absent columns,
   safe labels, feed identity and the 1 MiB boundary. Run Python discovery.
2. Lua builder owns activity.lua, panel.lua, minions.lua and README.md.
   Decode optional extensions defensively, build choices, filter views
   and render the picker and scoped panel. Route picker keys before
   shortcuts, using cached data only. Document controls and compatibility.
   Run existing feed and block checks against disposable servers.
3. Independent tester owns tests other than test_watch.py. Start with
   synthetic snapshots against the public block keys, then exercise two
   panes with one synthetic SQLite watcher. Cover the full increment 1
   matrix including stale recovery, rapid reorder and removal, collisions,
   compact bounds, plugin reload, privacy and old feeds. Check v0.3.0
   reader against new output using a temporary copy from the tag and
   confirm picker keys have no database path or extra reads. Record
   reproducible checks and report gaps to builders.

## Integration and delivery

After all three tracks, resolve failures with the owning builder. Have
the tester run python3 -B -m unittest discover -s tests, sh tests/feed.sh
and sh tests/block.sh on the integrated commit plus any new suites.
Review evidence and git diff --check before delivery. A delivery worker
records the completed increment in NEXT-THEME.md, opens one PR, verifies
required checks and merged content on main, then tags the verified merge
and publishes v0.4.0 if still next. Verify the release and smoke-test
its downloaded source on disposable Rex. If delivery fails, preserve
the branch, report the failed step and resume there. For a regression
restore v0.3.0 as described in the design. Start research only after
picker delivery. No production deployment.
