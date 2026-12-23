# Native block implementation plan

Prerequisites are the reviewed [block design](block.md), [PANEL.md](../PANEL.md),
the v0.2.0 reader and preview.3 API 65. Work in parallel on
feature/activity-block. Use the same folder for all Lua modules.
Commit and verify pushes only for assigned paths.

## Interface

panel.lua returns a module. Call panel.layout(view, width, height, first,
motion, ascii, tick, now) with activity.read's view, integer dimensions,
one-based desired first row, booleans, animation frame 0–3 and epoch
seconds. Return {lines=..., first=..., moving=...}. Each line is an array
of {text=string, style=string} spans using plain, bold, muted, mint or
amber. Include empty lines explicitly. Return the clamped index (1 if
empty) and whether motion is enabled for any visible active row. No
dependencies or state in the layout function. The plugin owns rendering,
timers and ID anchoring. Use the path, motion and ascii options from
block.md and the keys and thresholds in PANEL.md.

## Parallel assignments

1. Plugin builder owns minions.lua and example/init.lua. Implement the
   lifecycle and span adapter, requiring panel and activity. Use the
   sample declaration rex.plugin { name = "minions", module = "minions" }.
   Check isolated config with both modules present after task 2.
2. Layout builder owns panel.lua. Implement the interface and layouts,
   colors and fallback. Check cell budgets against PANEL.md. Coordinate
   fixes with the tester after the combined run.
3. Tester owns tests/block.sh and any tests/block_* helpers. Build the
   isolated preview.3 harness in parallel using tests/feed.sh as a guide.
   Only use temporary synthetic data and servers. After 1 and 2 land,
   run sh tests/block.sh. Exercise the section 3 matrix in THEME.md.
   Test layout directly in a temporary Lua test plugin at all requested
   sizes if CLI resizing is unavailable. Verify pulse phases, static
   rows, boundaries, scroll and clipped output deterministically. Capture
   real plain and VT frames and test keys, source transitions, stale and
   recovery, reload and close. Use bounded retries to allow server
   throttling. Always clean up. Return actual coverage and limitations.
4. Documentation builder owns README.md. Provide tested-version targets,
   install and removal, private watcher setup, safe config merge and
   explicit CLI targets, controls, caveats and test commands. Keep visual
   study links. Check instructions against the final files.

## Delivery

After these four complete the coordinator assigns Release, owner of
THEME.md and shipment. Verify on a clean export with python3 -B -m
unittest discover -s tests, sh tests/feed.sh and sh tests/block.sh.
Return failures to owners and repeat until green. Do not use actual
Codex records without consent. Record any skipped validation. Merge one
PR under repository protections, tag the verified merge v0.3.0, publish
and verify the source release. Repeat the block smoke test on the
downloaded package. Rollback follows block.md.
