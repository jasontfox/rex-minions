# Packaging work for v0.6.0

After approval of [the design](watcher-default.md), run three tracks in
parallel on feature/watcher-default. All Rex tests use isolated API 65
servers, synthetic inputs and private homes.

1. Lua builder owns minions.lua and panel.lua. Add optional path and
   external boolean options, resolve once on create, key scope on the
   resolved source and use it for polling. Implement all protected checks
   in the design. Preserve healthy data and stale rows. Render fixed
   hints including Python, watch.py or HOME when relevant at normal width.
   Run layout, reader and native block regression tests.
2. Test builder owns tests/default_smoke.py, using the existing Lab.
   Run block new without an options argument. Cover exact default,
   explicit external with and without path, custom, relative and empty
   paths, healthy manual feed and fixed safe hints for missing and
   invalid prerequisites. Cover absent files, directory targets, non-executable
   Python, unreadable helper, symlink success, and relative overrides for
   both Python and the helper (no fallback). Verify that empty server
   overrides use the defaults on API 65 and that an empty block path stays
   invalid. Cover invalid home and invalid script directory.
   Assert omitted path with failed home lookup clears seeded prior feed
   and scope state and shows HOME, while absolute external reads still work.
   Inject lookup or permission failures in disposable Lua copies as needed.
   A marker executable must stay unused across config check, load and
   panel openings. Also supply marker executables as custom and exact
   default input files in external mode and check contents and timestamps
   remain unchanged with no marker execution or output files. Confirm no private paths leak into panel errors.
   Run standalone with python3 -B after track 1 lands.
3. Documentation builder owns README.md and example/init.lua. Verify
   install paths against Rex and document co-installation, server
   overrides, default and external modes, the continuing manual writer
   requirement and v0.5.2 rollback. Check example configuration.

Once all tracks pass, delivery updates WATCHER-THEME.md progress, runs
python3 -B -m unittest discover -s tests, sh tests/feed.sh, sh tests/block.sh
and both picker_smoke.py and default_smoke.py under tests with python3 -B.
Check the diff and pushed head. Open one PR to main, satisfy checks, merge
and verify the tree. Tag the merge with annotated v0.6.0, publish a GitHub
release, compare the downloaded source to the tag and run default_smoke.py
from it. Keep the installed server untouched. Increment 2 follows delivery.
