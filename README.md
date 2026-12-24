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
block list. Open Minions with no options to start the private watcher in
the background and read `~/.rex-minions/activity.json` under the Rex
server account's home.

```sh
session='YOUR_SESSION_ID'
rx block list -s "$session"
anchor='YOUR_ANCHOR_BLOCK_ID'
block=$(rx block new -s "$session" -b "$anchor" local.minions.activity)
rx block inspect -s "$session" "$block"
```

An explicit path matching the standard feed uses managed mode. A different
absolute `path` selects an external feed. An empty or relative `path` is
invalid. Use `"external": true` to select
external mode even for the standard feed. External panels read the
existing snapshot independently of the managed watcher. For example, open
the standard feed in external mode or pass a custom absolute path from
the server:

```sh
rx block new -s "$session" -b "$anchor" local.minions.activity '{"external":true}'
rx block new -s "$session" -b "$anchor" local.minions.activity '{"path":"/absolute/feed/activity.json"}'
```

Use **Up** and **Down** to scroll by task and **m** to toggle the activity
pulse. Press **v** in the main view to show the running Minions version
in the footer for four seconds. In the session picker, **v** types into
the search field. The panel saves the motion choice across plugin reloads. To start
with the pulse off, pass `{"motion":false}` as the options argument.
Include `"ascii":true` in that JSON object if your terminal font lacks the
glyphs or displays them wider than one cell. The panel needs at least 24
columns and six rows.

## Managed watcher

The first managed panel starts the watcher. Managed panels across sessions
on the same Rex server share it. A hidden panel or disconnected client
still counts until the block closes. Closing the last managed panel stops
the child owned by the plugin. Plugin or server shutdown also stops its
child. When managed blocks are restored, the plugin starts a watcher again.

The helper uses `CODEX_HOME` from the Rex server process environment or
defaults to `~/.codex`. It uses `CODEX_SQLITE_HOME` or defaults to the
selected Codex home for SQLite. Set `MINIONS_PYTHON` or `MINIONS_WATCHER`
in the same environment to override `/usr/bin/python3` or the `watch.py`
beside the plugin. Use absolute paths. Empty overrides use the default
paths. Python must be executable and the script must be readable.

The watcher creates the feed directory with mode 0700 under an existing
trusted parent. It requires the directory to be owned by the server
account and rejects a symlink at the directory leaf. It writes the private
`activity.json` atomically with mode 0600 and a 1 MiB size limit.

Follow **Check Minions Python**, **Check Minions watch.py** or **Check
server HOME** to check the corresponding server setting. If **Retrying
Minions** persists, check the feed directory owner, permissions and
parent. The plugin spaces launch retries up to 30 seconds apart. If the
feed reports sampling errors, check the Codex and SQLite directories and
schema. The running watcher keeps sampling the read-only databases every
second and can recover when they return. If the panel shows **Update Rex
for Minions**, check the server version against the requirement above.
Close all managed panels and reopen one after addressing it to resume
automatic attempts.

## Use a manual writer

An existing manual writer can keep publishing the standard feed. The
exclusive lock allows one writer in the output directory. When the manual
writer is publishing, managed panels use its snapshots and leave it running
when they close. Open managed panels can take over after it stops.

For a standalone feed or an external panel, run the helper as the Rex
server account from the Minions source directory:

```sh
python3 watch.py --directory "$HOME/.rex-minions"
```

Use a separate absolute output directory for each Codex home. Pass
`--home /absolute/codex/home` and `--db-dir /absolute/sqlite/directory`
to override either source path. Start the manual writer with the same
sources as the Rex server if it shares the standard feed. Use `--once`
for one sample. Exit code 75 means the feed lock is busy. Stop a
foreground writer with **Ctrl-C**.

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

### Set the session from a Codex skill

Use `set_session` on the target Minions block. The Rex session ID selects
where to send the call. The full `CODEX_SESSION_ID` from the coordinating
Codex process selects what that block shows. Use the `rx` helper above.

```sh
# Set session and anchor to the target Rex session and anchor block.
args=$(python3 -c 'import json, os; print(json.dumps({"session_id": os.environ["CODEX_SESSION_ID"]}))') || exit 1
block=$(rx block list -s "$session" --json | python3 -c '
import json, sys
blocks = json.load(sys.stdin)["blocks"]
print(next((b["block_id"] for b in blocks if b["flavor"] == "local.minions.activity"), ""))
') || exit 1
if [ -z "$block" ]; then
    block=$(rx block new -s "$session" -b "$anchor" local.minions.activity) || exit 1
fi
rx block call -s "$session" -b "$block" set_session "$args"
```

The call closes the picker and applies the same saved filter as a keyboard
selection. Other blocks keep their own filters. The response includes
`session_id` and `matched`. A false match means the session is absent from
the current picker data. The filter stays active and picks up new activity
automatically, so the skill can call immediately after opening the block.
IDs match exactly and contain 1–128 ASCII letters, digits, underscores or
hyphens. Invalid requests leave the selection unchanged.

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
nothing uses them. If you also ran a foreground writer, stop it with
**Ctrl-C** when no panels need it. After all writers have exited, delete
`activity.json`, `.watch.lock` and the empty directory if you no longer
need the feed.

## Roll back to v0.6.0

Record the feed path and options for each panel, then close the panels.
Install the three Lua files and `watch.py` from v0.6.0 together. Check the
config and reload the selected server as above. Keep an existing manual
writer running or start the v0.6.0 helper manually using the command above.
Reopen the panels with their recorded options.

## Roll back to v0.5.2

Record the feed path and options for each panel, then close the panels.
Copy `minions.lua`, `activity.lua`, `panel.lua` and `watch.py` from the
v0.5.2 source archive to the install directory. Keep the plugin declaration,
check the config and reload the selected server as above. Continue running
an existing manual writer, or start the v0.5.2 helper with the same source
and output settings. If replacing a running writer, stop it before
starting the other helper. Reopen each panel with an explicit absolute
`path`, including for the standard feed, and omit `external`.

## Test and preview

Before tagging a release, set `VERSION` in `minions.lua` to the full tag
including the leading `v`. The native block smoke test checks this on tag
builds. Unreleased builds use a `-dev` suffix.

From the source directory, with the target Rex version on PATH:

```sh
python3 -B -m unittest discover -s tests
sh tests/feed.sh
sh tests/block.sh
python3 -B tests/picker_smoke.py
python3 -B tests/default_smoke.py
python3 -B tests/lifecycle_smoke.py
```

The smoke tests use disposable Rex servers and synthetic data.

The Docker test exercises managed panel restoration after a SIGTERM restart
and v0.5.2 rollback on the same private data volume. Use a local Docker
daemon with Linux amd64 support. Pass absolute paths to the candidate
source directory, the verified v0.5.2 source directory and the Rex binary
specified in the [Docker verification design](docs/watcher-docker.md).
The candidate directory must include the test files.

```sh
sh tests/docker.sh /absolute/candidate /absolute/v0.5.2 /absolute/bin/rex
```

Docker needs network access to build the Debian image and install Python.
The test containers run with networking disabled. The script removes the
test containers, volume and image when it exits.

- [PANEL.md](PANEL.md) has the layouts, motion sequence and display states.
- [panel.html](panel.html) is an offline browser study with fictional
  threads and fixed ages. Open it directly to preview both layouts.
