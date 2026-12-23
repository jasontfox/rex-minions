# Rex Minions

Minions shows recorded Codex activity from all sessions in one configured
Codex home in a native Rex block. Each row shows an open thread, its session,
the latest recorded item and its age.

## Compatibility

Use Rex Server 1.1.0-preview.3 (API 65) and a compatible Rex client. The
watcher requires Python 3.10+ on POSIX and uses the standard library. The
feed expects the `state_5.sqlite` and `thread_history_1.sqlite` schemas
investigated with Codex CLI 0.179.0. These are internal, version-specific
databases.

## Start the private watcher

On the Rex server host, open the unpacked Minions source directory as the
user running Rex. Start this foreground command in its own terminal:

```sh
python3 watch.py --directory "$HOME/.rex-minions"
```

Run one watcher per Codex home. Use a separate absolute output directory
for each home, with an existing trusted parent. The watcher creates the
directory with mode 0700 and requires it to be owned by the running user.
It rejects a symlink at the directory leaf. Panels can share the atomically
replaced `activity.json` file (mode 0600, at most 1 MiB).

The watcher uses `CODEX_HOME` or defaults to `~/.codex`. It uses
`CODEX_SQLITE_HOME` or defaults to the selected Codex home for SQLite.
Pass `--home /absolute/codex/home` and `--db-dir /absolute/sqlite/directory`
to override either path. Use `--once` for one sample with a nonzero exit
on failure. The watcher opens both databases read-only and retries each
second. If the feed stays degraded, check the paths, permissions and schema.

## Install and open the native block

Run these commands on the server host from the Minions source directory.
Choose the server explicitly. `rex config check` on that host can locate
the account's default config. If the server was started with `--config`,
use that file.

```sh
server='YOUR_SERVER_ADDRESS_OR_LABEL'
config='/absolute/path/to/the/server/init.lua'
rx() { rex -S "$server" --autostart=false "$@"; }
rex config check "$config"
config_dir=$(dirname "$config")
cp -i minions.lua activity.lua panel.lua "$config_dir/"
```

Keep the three Minions modules together. If a destination file already
exists, confirm it belongs to Minions before replacing it. Add the following
line once to the existing config, preserving its other settings and plugin
declarations. For a new config, [example/init.lua](example/init.lua) contains
the same declaration.

```lua
rex.plugin { name = "minions", module = "minions" }
```

Check that Rex resolves the intended Minions module and reports no errors
before reloading. Reload applies the entire configuration to the selected
server. Wait for `local.minions.activity` to show as available.

```sh
rex config check "$config"
rx config reload
rx block types
rx ls
```

Choose a session ID from `rx ls` and an anchor block ID from that session's
block list. Set `feed` to the absolute snapshot path on the server.

```sh
session='YOUR_SESSION_ID'
rx block list -s "$session"
anchor='YOUR_ANCHOR_BLOCK_ID'
feed="$HOME/.rex-minions/activity.json"
options=$(python3 -c 'import json, sys; print(json.dumps({"path": sys.argv[1]}))' "$feed")
block=$(rx block new -s "$session" -b "$anchor" local.minions.activity "$options")
rx block inspect -s "$session" "$block"
```

Use **Up** and **Down** to scroll by thread and **m** to toggle motion.
The panel saves the motion choice across plugin reloads. To start with a
steady indicator, add `"motion": False` to the Python options dictionary.
Add `"ascii": True` for fonts that lack the panel glyphs. The panel needs
at least 24 columns and six rows.

## Read the activity

Recent rows have an open turn with a turn start or item completion recorded
within 60 seconds. Quiet rows are older open turns. Short turns can pass
between polls, and long silent work can look quiet. The feed cannot verify
process liveness, current tool execution or pending approval. If updates
fail or the last successful sample is more than five seconds old, the
panel shows a warning and freezes any cached rows.

Anyone who can view the pane can read its agent metadata. The snapshot
includes thread, turn and session IDs, optional sanitized names or roles,
record categories and timestamps. It excludes prompts, titles, paths,
arguments, reasoning, logs and outputs. See the [feed contract](docs/feed.md).

## Remove the block

Close each Minions pane using its session and block ID:

```sh
rx block close -s "$session" "$block"
```

Remove the Minions declaration from the server config, run
`rex config check "$config"`, then run `rx config reload` to apply the
change to that server. Remove the three installed Minions modules once
nothing uses them. Stop the foreground watcher with **Ctrl-C** when no
panels need it. The snapshot will go stale. After stopping the watcher,
delete its `activity.json` and `.watch.lock` files and the empty directory
if you no longer need the feed.

## Test and preview

From the source directory, with the target Rex version on PATH:

```sh
python3 -B -m unittest discover -s tests
sh tests/feed.sh
sh tests/block.sh
```

The smoke tests use disposable Rex servers and synthetic data.

- [PANEL.md](PANEL.md) has the layouts, motion sequence and display states.
- [panel.html](panel.html) is an offline browser study with fictional
  threads and fixed ages. Open it directly to preview both layouts.
