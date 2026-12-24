# Docker verification and release

[Increment 3](../WATCHER-THEME.md) verifies the v0.7.0 behavior without
changing the running installation. Use a disposable Linux amd64 Docker
container on a GitHub-hosted Ubuntu runner. This workspace has no Docker
daemon. Use the same reproducible test script locally wherever Docker
is available. No Docker client or daemon access inside the image.

## Image and state

Start with Debian bookworm slim and distribution Python 3.11. Pin the
[official Rex archive](https://blob.superlogical.com/download/rex/preview/1e625b63678f34ed0d18abe8de2cce6bd3308c30/rex-linux-amd64.tar.gz)
by SHA256 7d550c4a61b7c1ab010a5c560fe495afd0b42bb130e402467c04fdb0ebf8ebf3
and check 1.1.0-preview.3 API 65. Use a non-root account, foreground
rex server run with session restore enabled and Docker --init for signal
forwarding and reaping. No systemd. Keep the installed example config,
Lua modules and watch.py on a read-only mount. Use a separate private
writable volume with the account home, synthetic Codex fixtures, Rex
state and default feed. Use a local Unix socket and no network at runtime.
Use unique resource names and cleanup traps including failed runs.

## Evidence required

* Assert non-root identity, read-only plugin, private writable home and
  no initial watcher after config check and startup. Open an external-only
  panel, verify fixture rendering and zero launches. Close it.
* Open through block new with no options. Confirm fixture text, advancing
  healthy feed, one writer and private modes. Reload configuration and
  restart the plugin. Check restored operation and cleanup of replaced
  children. Leave the panel open for a real docker restart with SIGTERM.
* Without creating a new block, locate the saved session and Minions
  panel. Change synthetic data and require new panel text and advancing
  samples with one writer. Close the last panel and require no remaining
  child. Stop the container gracefully and check exit status.
* Exercise v0.5.2 from its verified archive on the same data volume after
  stopping the new container. Use separate Rex state or close incompatible
  saved blocks first. Start the old manual writer, open the old plugin
  with explicit path and verify fresh rendered data and writer survival
  on panel close. Stop it cleanly.

Use a read-only contents token and no secrets. Run on pull requests and
version-tag pushes. Test PR checkout files and, on tags, install from the
downloaded GitHub source archive verified against the tag before executing
it. Obtain rollback source at v0.5.2 and compare it with the Git tree at
bc7667d52f72c362627624aa434ff1bf0c6d2744. Require green PR and tagged
Docker runs before publishing. Keep production rollout separate.

Record the same container ID and changed StartedAt across docker restart
with a 30 second grace period. Check Docker events for a clean die (exit
zero) before the next start and no forced kill. Use explicit SIGTERM as
the stop signal. This terminates the old PID namespace before replacement.
Record distinct writer identities using PID plus start time across restart.

For rollback download https://github.com/jasontfox/rex-minions/archive/refs/tags/v0.5.2.tar.gz
and compare every extracted file and executable mode with git archive of
the pinned commit above before installing those extracted files. Apply
the same verification to the candidate tag against its peeled commit.
Gate both PR and tag runs on the Python unit, feed, native block, picker,
default and lifecycle suites on Linux with the same Rex binary, alongside
the Docker test. Use a full checkout for the picker's v0.3.0 fixture.

Compare both archives in memory against git archive before materializing
files. Accept only a single enclosing directory with safe relative names,
regular files and directories. Reject duplicates, traversal, absolute
names, links and special entries. Write verified files to fresh staging
directories only, using the Git manifest's paths and modes.
