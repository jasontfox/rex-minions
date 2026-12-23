# Native Minions block

The v0.2.0 feed and Lua module are the data boundary. Use the layouts
and motion rules in [PANEL.md](../PANEL.md). A sample init.lua registers
the minions plugin. minions.lua declares local.minions.activity with
rex.block_type and requires adjacent activity.lua and panel.lua.
A new block receives a required path string (absolute activity.json
filename on the server), optional motion boolean and optional ascii
boolean. No user shell, PTY, database connection, RPC data export or
per-session selector. Anyone viewing the pane sees the summary.

## Lifecycle

In create initialize saved motion only when nil, default true. Rebuild
the view, scroll anchor and scheduling flags in cache. Read immediately
then every second via activity.read(path, previous, os.time()). Reject
relative paths and show a short source warning without echoing the path.
Replace the view in one step. No file access in draw. On failure, freeze
motion, suppress counts, show error or stale age and dim prior rows.
Never show an unhealthy new pane as empty. Empty means a healthy zero.

Redraw after a sample or key change. Use a single chained 250 ms after
callback per block only while motion is enabled and recent rows are in
the viewport. A pending callback must recheck eligibility and stop on
the first ineligible tick. Guard against duplicate chains on fast toggles.
Use fractional rex.time.now() to compute the global frame, plus each
row's phase modulo four. No I/O on animation frames. Resume after resize
or scroll by the next sample. Let Rex throttle unseen clients. Keep timers
instance-scoped and verify close and plugin reload in isolation.

## Grid

Separate layout from frame output. Clip using cell width, limiting text
to ASCII and the documented single-cell glyphs. Render mint pulses,
muted IDs and amber warnings using callable Rex styles, with a printable
ASCII mode for unsupported fonts. Show uncertain membership with ?,
retaining fully distinct thread aliases. Include position, total and
motion control when there are rows. At 24×6 use the exact six-line
structure in PANEL.md. Below either minimum show a clipped resize hint.
At larger sizes prioritize complete data rows over decorative dividers.
Show ages with s, m, h, d units, cap at 99d+ and show ? for unknown.
Up/Down scroll one thread at a time. Track an off-top anchor by full
thread ID across snapshots. Follow the first row at the top, clamp on
resize or removal and keep the last row reachable. Keep inputs responsive
on an empty or failed feed. The m key also works before data arrives.

## Release gate

Exercise the matrix in THEME.md section 3 on a private Rex server with
synthetic multi-session input. Where client dimensions cannot be set via
CLI, also exercise the same layout function with exact synthetic frame
sizes and document the difference. Use real history only with separate
consent and keep it out of all artifacts. Document installation, removal
and the server-wide scope of reload. Roll back by removing the declaration
and stopping the watcher. Do not modify the active server during tests.
