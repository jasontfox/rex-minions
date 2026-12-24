# Rex Minions

Minions shows recorded Codex activity from all sessions in one configured
Codex home in a native Rex block. Each row shows a task, an icon for its
latest recorded activity and a session alias. Each pane can focus on one session.

## Compatibility

Use Rex Server 1.1.0-preview.3 (API 65) and a compatible Rex client. The
watcher requires Python 3.10+ on POSIX and uses the standard library. The
feed expects the `state_5.sqlite` and `thread_history_1.sqlite` schemas
investigated with Codex CLI 0.179.0. Recent session history uses optional
columns verified in Codex CLI 0.180.0. These are internal, version-specific
databases. Older feeds support open sessions and show **Recent unavailable**
in the picker. The v0.3.0 block can still read new snapshots.

## Start the private watcher

On the Rex server host, open the unpacked Minions source directory as the
user running Rex. Panels in v0.6.0 still need a manually started writer.
Keep an existing writer for the standard feed running, or start this
foreground command in its own terminal:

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
cp -i minions.lua activity.lua panel.lua watch.py "$config_dir/"
```

Keep the three Minions modules and `watch.py` together. If a destination file already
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
block list. Opening with no options reads `~/.rex-minions/activity.json`
under the Rex server account's home.

```sh
session='YOUR_SESSION_ID'
rx block list -s "$session"
anchor='YOUR_ANCHOR_BLOCK_ID'
block=$(rx block new -s "$session" -b "$anchor" local.minions.activity)
rx block inspect -s "$session" "$block"
```

The default mode checks for executable Python and readable `watch.py`.
Set `MINIONS_PYTHON` or `MINIONS_WATCHER` in the Rex server process
environment to override `/usr/bin/python3` or the helper beside the plugin.
Use absolute paths. Rex API 65 treats empty overrides as unset and uses
the defaults. A nonempty invalid override fails its prerequisite check.
These settings control the panel's prerequisite checks.
Use the corresponding executable and script in the manual writer command
if you want it to use those paths. Set `CODEX_HOME` and `CODEX_SQLITE_HOME`
in the writer's environment when using a custom Codex home or SQLite
directory.

An explicit path matching the standard feed uses default mode. A different
absolute `path` selects an external feed. An empty or relative `path` is
invalid. Use `"external": true` to select
external mode even for the standard feed. External mode reads the existing
snapshot and skips the watcher prerequisite checks. For example, open the
standard feed in external mode or pass a custom absolute path from the
server:

```sh
rx block new -s "$session" -b "$anchor" local.minions.activity '{"external":true}'
rx block new -s "$session" -b "$anchor" local.minions.activity '{"path":"/absolute/feed/activity.json"}'
```

Use **Up** and **Down** to scroll by task and **m** to toggle the activity
pulse. The panel saves the motion choice across plugin reloads. To start
with the pulse off, pass `{"motion":false}` as the options argument.
Include `"ascii":true` in that JSON object if your terminal font lacks the
glyphs or displays them wider than one cell. The panel needs at least 24
columns and six rows.

## Pick a session

Press **s** to open the picker. Use **Up** and **Down** or type a fragment
of a displayed task label, its original task slug, or the full session ID.
Search ignores ASCII letter case.
**Backspace** edits the search, **Enter** applies the highlighted choice,
and **Escape** keeps the previous scope. Press **a** in the main view to
restore **All sessions**. **Unassigned** groups open rows whose session
membership could not be confirmed.

The picker shows open sessions, then up to 20 sessions recently observed
ending within 24 hours. A finished selection displays its recorded outcome.
If the session falls out of the index, the pane keeps the filter and displays
**Session unavailable**. Each pane saves its selection across plugin reloads
and resets it when the resolved source path or confirmed feed identity changes.

## Read the activity

The task label shows the final segment of the delegation name, with its
initial letter capitalized and underscores and hyphens displayed as spaces.
Rows fall back to their role,
then to **Main** for confirmed roots or **Agent** for other threads.
Each task has its session alias on the line below. A `?` marks uncertain
membership. The scope header shows the recent and quiet task counts.

| Latest activity | Icon | ASCII |
| --- | --- | --- |
| Command | ❯ | `>` |
| Tool | ⚙ | `*` |
| File change | ✎ | `/` |
| Message | ✉ | `@` |
| Turn start | ▶ | `+` |
| Other | ◇ | `?` |

The icon is mint through 15 seconds since the event, amber from 16 through
60 seconds, and muted after that or when the time is unknown or the feed
is unhealthy. A separate pulse beside the icon moves on recent rows when
motion is on.

Recent rows have an open turn with a turn start or item completion recorded
within 60 seconds. Quiet rows are older open turns. Short turns can pass
between polls, and long silent work can look quiet. The feed cannot verify
process liveness, current tool execution or pending approval. If updates
fail or the last successful sample is more than five seconds old, the
panel shows a warning and freezes any cached rows.

Anyone who can view the pane can read its agent metadata. The snapshot
includes thread, turn and session IDs, sanitized task labels,
record categories, timestamps, and recent session outcomes. Scoping changes
the view only. It excludes prompts, titles, paths,
arguments, reasoning, logs and outputs. See the [feed contract](docs/feed.md).

## Remove the block

Close each Minions pane using its session and block ID:

```sh
rx block close -s "$session" "$block"
```

Remove the Minions declaration from the server config, run
`rex config check "$config"`, then run `rx config reload` to apply the
change to that server. Remove the installed Minions modules and helper once
nothing uses them. Stop the foreground watcher with **Ctrl-C** when no
panels need it. The snapshot will go stale. After stopping the watcher,
delete its `activity.json` and `.watch.lock` files and the empty directory
if you no longer need the feed.

## Roll back to v0.5.2

Record the feed path and options for each panel, then close the panels.
Copy `minions.lua`, `activity.lua`, `panel.lua` and `watch.py` from the
v0.5.2 source archive to the install directory. Keep the plugin declaration,
check the config and reload the selected server as above. Continue running
the manual writer. If replacing a running writer with the v0.5.2 helper,
stop it first and then start that helper with the same source and output
settings. Reopen each panel with an explicit absolute `path`, including
for the standard feed, and omit `external`.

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
