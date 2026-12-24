# Docker work for v0.7.1

Build three tracks in parallel from the [approved design](watcher-docker.md).
The coordinator owns integration on feature/watcher-docker. Freeze these
interfaces before work. Use synthetic data and disposable servers only.

1. CI builder owns .github/workflows/watcher.yml, tests/archive.py and
   tests/test_archive.py. Use a full checkout without persisted credentials,
   contents read only, PR and version-tag triggers. Verify the pinned
   rollback archive on both runs and tagged source on tag runs as designed.
   Unit-test rejected unsafe names, types, duplicates, wrong modes and
   content before writes. Download and verify the designed Rex binary,
   add to PATH and run the full design suite on the Ubuntu host from the
   checkout. Separately invoke sh tests/docker.sh CANDIDATE ROLLBACK REX
   with absolute paths to current and old source roots and the verified
   executable. Test against real v0.5.2 and v0.7.0 archives locally.
2. Container builder owns tests/docker.sh, tests/Dockerfile and README.md.
   Implement that entry point, stage only needed files and mount each
   release's plugin and example config read-only at /plugin with init.lua,
   three Lua files and watch.py. Mount current source tests read-only at
   /tests. Set HOME=/data/home with 0700 permissions, Python at /usr/bin/python3,
   user UID 10001, CODEX_HOME=/data/home/.codex, Unix socket
   unix:///data/rex.sock, private writable named volume /data, separate
   server state per version. Initialize ownership before launch. Use
   docker exec with python3 -B /tests/docker_probe.py PHASE for cold,
   restored and rollback in order. Own restart events, exit codes, image
   and volume cleanup, runtime isolation and usage docs. Check shell syntax.
3. Probe tester owns tests/docker_probe.py. Implement the three phases
   above. Wait for availability with deadlines. Cover all designed in-image
   assertions including configuration check, external mode, reload, writer
   counts, private permissions, advancing samples, changed rows, saved
   panel identity and distinct PID plus start ticks across restart using
   a small record in HOME. Ensure the manual writer uses /plugin/watch.py,
   refreshes the old panel and survives close. Rehearse with disposable
   Rex locally where possible. Docker-specific assertions run in CI.

When all tracks land, delivery checks the diff, runs the six design suites
locally, records theme progress and opens one PR. Require both container
and suite success at the final PR revision, fixing failures on that branch.
Verify merge tree, remote main and annotated v0.7.1 tag targeting the merge.
Require the tag workflow at the verified SHA, including downloaded install
and rollback, before publishing the GitHub release. If it fails, withhold
publication and preserve the tag. Do not migrate the live installation.

Run each container with --network none and inspect NetworkMode before
probes. Use --init, explicit SIGTERM, 30s timeout and verify same ID,
changed StartedAt and die/start event ordering before restored. Cold
leaves the managed block open and saves session and block IDs, writer PID
and start ticks in HOME/restart.json. Restored consumes that record and
closes the verified panel after the data test. Stop before rollback using
the same volume. Each phase exits zero only on success. Fail fast with
diagnostics and always clean up isolated resources on failure.

The three positional arguments are absolute current source directory,
absolute v0.5.2 source directory and absolute Rex binary file respectively.
Both roots supply example/init.lua, minions.lua, activity.lua, panel.lua
and watch.py. The shell selects the current root for cold and restored,
then v0.5.2 for rollback, mounting only the selected plugin at /plugin.
Use rex server run --config /plugin/init.lua --listen unix:///data/rex.sock
with --state-dir /data/current --restore=true for the first container,
then --state-dir /data/rollback --restore=false for the old version.
