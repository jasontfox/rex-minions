# Activity icons

Simplify the native v0.5.0 panel. Show one line per task at all supported
sizes. Lead with a stable activity icon, then a narrow pulse when motion
is enabled, the readable task and muted session alias. Retain the alias
and uncertainty marker for cross-session context. Keep aligned TASK and
SESSION headings at wide sizes. At 24 columns reserve the alias first,
shortening the task with the existing compact helper if needed.

Remove visible thread IDs, numeric ages and last-record text from all
task rows. Remove elapsed times from the normal header, finished scope
and picker while retaining outcomes, counts and the stale warning with
last-read time for diagnostics. IDs stay internal for identity, ordering
and scroll anchoring. No change to the feed or live installation.

| Last recorded category | Icon | ASCII |
| --- | --- | --- |
| Command | ❯ | > |
| Tool | ⚙ | * |
| File change | ✎ | / |
| Message | ✉ | @ |
| Turn start | ▶ | + |
| Other | ◇ | ? |

Use single-cell text glyphs without emoji selectors on Rex API 65.
Use the ascii option for terminals with incompatible widths. The watcher
already maps unknown item types to Other. Keep strict reader validation. Color only the icon
by seconds since the latest recorded task event, using the current feed's
row.at or synthetic age. Mint through 15 seconds, amber from 16 through
60, muted gray thereafter or for invalid, future, stale or missing times.
Update on normal polls even with motion off. Keep the icon stable during
animation and use the existing phase and m toggle for a separate muted one-cell
pulse on recent healthy rows. Reserve its cell when stationary. Keep quiet
grouping, scrolling, keyboard selection, ASCII fallback and resize hints.

Verify all icons, age boundaries, stale recovery, motion, compact and
wide native frames, privacy of removed fields and v0.3 interoperability.
Show a disposable native capture in Leaf.

Use whole elapsed seconds (floor nonnegative ages). Cycle ▂ ▅ █ ▅ or
ASCII . : * : using index (tick + row.phase) modulo four at the existing
4 Hz rate. Leave the cell blank on stationary, quiet and unhealthy rows.
Do not animate the icon or change the one-second data poll. Verify every
glyph's cell allocation in native Rex captures by checking alignment
with adjacent text. For incompatible fonts set the existing block option
`"ascii": True` at creation as described in README.md.
