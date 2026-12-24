# Default watcher package

Implement [increment 1](../WATCHER-THEME.md) on v0.5.2. Make the unchanged
local.minions.activity flavor usable without JSON options. This release
packages and validates the default source. Reading still needs a running
writer until increment 2 adds automatic lifecycle management.

Resolve the server account's absolute home via Rex. The single managed
feed is HOME/.rex-minions/activity.json. Omitted path and an exact match
select it, unless external=true. Any other supplied path stays read-only
and external. Relative or empty supplied paths remain invalid. Never
fall back to managed mode on bad input. Use the resolved path for state
identity and reads, without changing the v1 format or picker semantics.

Install watch.py beside the plugin, locating it from the plugin script
directory, with trusted server environment overrides MINIONS_WATCHER
and MINIONS_PYTHON (absolute paths only, Python defaults to /usr/bin/python3).
Use the existing CODEX_HOME and CODEX_SQLITE_HOME settings for the reader
under the same account. A missing home disables managed launch. Keep all
executable and output choices independent of block input. Do not use a
shell. No new dependencies or changes to the live server.

No child process is needed for this increment. Check managed prerequisites
on block creation using file metadata. Show a short fixed installation
hint for missing Python or helper when no healthy source exists. Preserve
healthy manual feeds, existing stale diagnostics and external mode. Document
the one-time install, controls, customization and rollback. Test fresh
no-options open, exact path, custom path, explicit external, missing files,
safe errors and zero launches on load, config check and external panels.

On Rex 1.1.0-preview.3 API 65, use protected rex.fs.home_dir() and
rex.fs.script_dir() calls and require absolute results beginning with /.
If home lookup fails or is invalid, an omitted path has no source, clears
prior feed state and displays a fixed home configuration hint. Supplied
absolute paths can still be read externally. Invalid script directory
disables the default helper only. Rex API 65's `os.getenv` reports empty
server overrides as unset, so use the defaults in that case. Reject
nonempty invalid overrides without fallback.
Use protected rex.fs.stat on final targets, allowing normal symlinks to
files. Require kind=file for both and executable=true for Python. Verify
helper readability with a protected binary read-only open and immediate
close. Failure gives the corresponding fixed Python or helper hint.
