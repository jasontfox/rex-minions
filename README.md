# Rex Minions panel study

This visual reference uses four fictional Codex threads. The browser study
shows the same fixed sample in wide and compact layouts and works offline.

- Open [PANEL.md](PANEL.md) in a Markdown viewer or editor for the layout
  examples, motion sequence and display states.
- Open [panel.html](panel.html) directly in a browser to see both layouts.
  Uncheck **Animate pulses** to show steady diamonds on recent rows.
  Quiet rows always show dots. A browser preference for reduced motion
  keeps the pulses still even when the checkbox is checked.

A passive panel can report only what appears in the recorded history.
An open turn can go quiet during a long command, and a quiet row does
not establish completion. The sample ages are fixed, and the browser
study never reads live sessions.

## Local activity feed

Run the foreground watcher as the Rex user on the Rex host. It requires
Python 3.10+ on POSIX and uses the standard library.

```sh
python3 watch.py --directory "$HOME/.rex-minions"
```

Use a separate private absolute directory for each Codex home. The watcher
creates the directory if absent, with an existing parent, and requires the
directory to be owned by the running user with mode 0700. It rejects a
symlink at the directory leaf. Run one watcher per home and let panels share
its `activity.json` file. The version 1 snapshot is at most 1 MiB and is
replaced atomically with mode 0600. Anyone who can see a panel can see
the included agent metadata. Keep the feed under a trusted parent.

Use `--home` to override `CODEX_HOME` (default `~/.codex`) and `--db-dir`
to override `CODEX_SQLITE_HOME` (default the selected home). Use `--once`
for a single sample with a nonzero exit on failure. The watcher reads
`state_5.sqlite` and `thread_history_1.sqlite` without changing Codex
configuration or writing to the databases.

The feed describes recent persisted activity across the configured home's
sessions. Short turns can be missed between polls, and long silent turns
can look quiet. Missing or incompatible stores produce an error snapshot.
The foreground watcher retries each second, including after file replacement.
If the feed stays degraded, check the selected paths, directory permissions,
and supported schema. Stop with Ctrl-C. The last snapshot remains on disk
and becomes stale after five seconds. To roll back, stop the watcher and
return to the previous release. See [the feed contract](docs/feed.md) for
the schema and reader behavior.
