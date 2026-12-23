# Minions   /   Codex activity

**All local sessions** · Design study with fictional agents. Each moving
pulse belongs to one thread. Age measures time since its last record.

```text
 CODEX                                  3 recent   1 quiet
 All sessions                              Recorded · 1s
 ─────────────────────────────────────────────────────────
       AGENT  THREAD  SESSION       LAST RECORD        AGE
 ▂▅█▃  Main    7a61   7a61          Message             2s
 ▅█▃▂  Atlas   1e03   7a61          Command             8s
 █▃▂▅  Main    3bd9   3bd9          Turn start         13s

 ─── Quiet · still open ──────────────────────────────────
 ····  Vega    f091   7a61          File change         4m
 ─────────────────────────────────────────────────────────
 ↑↓ scroll                                  m motion on
```

## Side pane   /   32 columns

```text
 CODEX     3 recent   1 quiet
 All sessions     Recorded · 1s

 ▂▅█▃  Main   7a61          2s
       7a61 · Message
 ▅█▃▂  Atlas  1e03          8s
       7a61 · Command
 █▃▂▅  Main   3bd9         13s
       3bd9 · Turn start
 ─── Quiet ───────────────────
 ····  Vega   f091          4m
       7a61 · File change

 ↑↓ scroll         m motion on
```

The first line shows name, thread ID and age. The second line pairs the session with the last recorded item. Atlas and
Vega share a session. The two Main rows belong to different sessions.
Short labels stand in for distinct full IDs. A question mark marks an
uncertain group. No session selection is needed.

## Motion study   /   one second

```text
             0 ms    250     500     750    1000
 Main  7a61  ▂▅█▃    ▅█▃▂    █▃▂▅    ▃▂▅█    ▂▅█▃
 Atlas 1e03  ▅█▃▂    █▃▂▅    ▃▂▅█    ▂▅█▃    ▅█▃▂
 Main  3bd9  █▃▂▅    ▃▂▅█    ▂▅█▃    ▅█▃▂    █▃▂▅
 Vega  f091  ····    ····    ····    ····    ····
```

Use four cells of mint on the terminal background, bright agent names,
muted session IDs and right-aligned ages. Use amber for source warnings.
Keep the text still. Phase comes from thread identity and survives scrolling.
Bar height is decorative. With motion off use a steady **◆** for recent
work and dots for quiet rows. ASCII fallback cycles a single star across
four cells and uses **+** when still.

## Reading the panel

- **Recent** means the latest turn is recorded open and a turn start or
  item completion was recorded within 60 seconds. A long command can go
  quiet. Fresh evidence restarts its pulse.
- **Quiet** keeps older open turns reachable. Completion, failure or
  interruption removes a row. No automatic expiry implies completion.
- **Recorded** shows time since a successful read. An old or failed feed
  freezes motion, replaces the counts with a warning and dims cached rows.

```text
 First read     Reading Codex history…
 Empty          No open turns recorded
 Stale          Updates paused · last read 18s ago
 Unavailable    History unavailable · retrying
 Too small      Resize to 24 × 6
```

Use one line per agent at 60 columns and above. At 32–59 use two.
At 24–31 retain the pulse, short thread ID and age, then session and
item. Collapse the header and hints before clipping a complete row.
Keep recent rows first, then quiet rows, with stable ID order within
each section. Scroll by agent and preserve the first visible thread
when scrolled. At the top, follow incoming activity.

See [the animated study](panel.html) in a browser and [the theme plan](THEME.md)
for data limits, dependencies and acceptance checks.

## Layout contract

This release delivers a reviewable visual reference. Later increments
connect the reader and render the grid. Each line fits its minimum width
in cells. Use disambiguated four-character aliases for crowded IDs and
a six-cell agent label, falling back to Agent. At minimum height use
one scope and health line, counts, two body lines, a position indicator
and a motion hint. Include quiet status via dots even without a divider.
Unknown age displays ? and stays still. Future samples invalidate the feed.
Ages above 99 days display 99d+. A stale read preserves only previously
trusted rows. Empty, error and resize screens take priority over hints.

At 24 × 6 show the one-based first visible position and total open thread rows across both sections.

```text
All sessions · 1s
3 recent   1 quiet
▂▅█▃  1e03            8s
      7a61 · Command
2/4   ↑↓ scroll
m motion on
```

Always expose the m toggle in the agent view. Rex has no verified OS
motion signal in this API. Honor a motion=false creation option before
the first frame, otherwise default on. Persist the user's subsequent
choice. On reload the saved choice wins over the creation option. The browser study respects prefers-reduced-motion.
