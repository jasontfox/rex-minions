# Minions · Codex activity in a Rex block

**Execution authorized · visual design passed independent review at f87ac5b. The coordinator selects the 60-second window and five-second timeout for this iteration. Human feedback remains welcome.** The first release should answer
which agents have recent recorded work, which session each belongs to and
how old the evidence is. Open one native Rex Lua block anywhere on the
host. Include every session in one configured Codex home, across projects,
Rex sessions and launches outside Rex. No session picker, pane mapping,
hook setup or changes to Codex. Anyone who can view the pane can read
its metadata.

## 1 · Settle the visual treatment · Delivered in v0.1.0

The coordinator confirmed that Leaf displayed [PANEL.md](PANEL.md). The
[browser study](panel.html) shows wide and compact layouts with fictional
agents from two sessions, fixed ages, three phase-offset pulses and a
static dotted quiet row. The visual reference documents the minimum layout,
empty and degraded states, and glyph fallback. The design uses a
60-second recency window and a five-second feed timeout.

Release verification covered the Markdown examples and browser study source.
Browser rendering and Rex glyph rendering remain unverified. The release
contains a visual study only. The feed and Rex block are future increments.
A passive reader can miss short or unpersisted turns, and a long silent
task can appear quiet. Recorded history cannot verify process liveness,
current tool execution or pending decisions.

## 2 · Build the read-only feed and shared Lua model · Delivered in v0.2.0

**Depends on** 1 and a verified project repository and integration branch.
Target Rex Server
1.1.0-preview.3, API 65. A disposable preview.3 probe confirmed file reads, JSON decoding,
wall-clock access and timer callback cache access.

- [x] Adapt the research monitor into one Python standard-library watcher
  per configured home. Start it explicitly on the block host, independently
  of panel lifetime. Respect CODEX_HOME and CODEX_SQLITE_HOME with explicit
  path overrides. Document start and stop. Avoid a daemon installer or
  third-party dependencies.
- [x] Open state_5.sqlite and thread_history_1.sqlite with mode=ro and
  query_only. Check columns, keep WAL reads short, release cursors before
  sleeping and never migrate, checkpoint or use immutable mode. Poll once
  per second. Compare data_version on each persistent connection, reopen
  on file replacement or failed reads and retry on the next one-second
  poll with a short SQLite busy timeout.
- [x] Choose the highest rollout ordinal per thread **before** filtering
  for inProgress. Include archived open turns and active children even
  after their parent finishes. Join state by full thread ID. Keep orphan
  history rows with unknown metadata. Missing history proves nothing.
  Use the latest item by ordinal for its type and completion time, falling
  back to turn start. Normalize milliseconds and seconds to UTC seconds.
- [x] Resolve groups via spawn edges and validated root session_meta headers.
  Bound the first line to 1 MiB, enforce resolved paths under sessions or
  archived_sessions, verify thread ID and cache successful lookups.
  Mark cycles, missing ancestry and ambiguous Guardian links uncertain.
  Never merge by cwd, nickname or prefix. Use full IDs internally and
  extend colliding display abbreviations or assign distinct compact aliases.
- [x] Atomically replace one private JSON file in an owner-only runtime
  directory per home (directory 0700, file 0600). Publish a heartbeat
  even on unchanged successful polls. One writer, many readers. Keep
  only schema version, last successful sample time, health code and rows
  with thread, turn, session, confidence, optional safe nickname/role,
  last item category and activity time. Sanitize controls and bound labels.
  Exclude prompts, titles, paths, arguments, reasoning, logs and outputs.
- [x] Keep Lua shared code small. Validate snapshots, reconcile by full
  thread ID, derive age, group ordering and phase, and format safe labels.
  An empty successful snapshot clears all rows. A failed, malformed,
  incompatible or expired one retains the last good rows under a warning.
  Unknown or future timestamps must never animate indefinitely. Recompute
  age locally even without a new file. No disk access in draw.

**Verification** · All 15 Python tests passed. The synthetic 872-thread
cold CLI sample took 0.349 s including startup and snapshot publication.
Two readers on a disposable Rex 1.1.0-preview.3 server (API 65) consumed
the same synthetic watcher snapshot and passed the Lua contract checks.
The harness verified server shutdown and temporary directory removal.

**Limitations** · The feed supports POSIX and the expected Codex SQLite
schemas. Separate database commits can briefly disagree, and late rollout
headers can take up to the next 30-second refresh to appear. Activity is
inferred from persisted turns and cannot establish process liveness.
The timing covers one synthetic cold run. Real multi-session validation,
production panel timers, reload behavior and rendering remain in increment 3.

## 3 · Ship the first non-terminal block · Delivered in v0.3.0

**Depends on** 2 passing the contract and Rex compatibility checks.

- [x] Ship the native `local.minions.activity` block, sample plugin
  registration and shared panel renderer. Preserve the motion preference
  across reloads and rebuild transient state and timers.
- [x] Poll the snapshot outside draw and render from cached data. Animate
  visible recent rows when motion is enabled, with stable per-thread phases.
  Support arrow scrolling, the `m` toggle, global counts and ASCII fallback.
- [x] Verify the pane flavor, plain and VT frames, viewport sizes, phase
  changes, quiet rows, reduced motion, scrolling, resize, reload and closure
  on disposable Rex 1.1.0-preview.3 (API 65).
- [x] Replay start, item, silence, resume and completion across two
  synthetic sessions. Check stale and malformed snapshots, recovery
  without reopening and phase changes while the watcher is paused.
- [x] Document installation, watcher lifecycle, compatibility, privacy,
  limitations and removal in [README.md](README.md).

**Limitations** · Validation used private synthetic SQLite fixtures and
disposable Rex servers. Layout checks used controlled server-side frame
sizes, and key-triggered captures refreshed unseen panes. Live GUI
rendering and animation cadence, actual Codex history and real multi-session
behavior remain unverified.

## Future execution and delivery

For each increment after authorization, branch from main per repository
conventions, push the design and run fresh-context EGM Goldfish review
until clean. Repeat review for the implementation plan. Assign independent
builder and tester work in parallel, then integrate and verify each change
through its PR and required checks. Follow repository release conventions
for semantic versions and verify GitHub delivery against the merged commit.
No rollout or configuration reload is part of planning.

## Research trail

- Rex block API (`rex-blocks-api/README.md`),
  Nightwatch (`rex-blocks-api/nightwatch.lua`) and
  isolated smoke test (`rex-blocks-api/smoke.sh`) cover grid
  drawing, lifecycle, timers and capture on preview.2.
- [Rex Server changelog](https://www.superlogical.com/rex/changelog?platform=server)
  documents preview.3 file access outside draw, saved state and throttling
  of unseen animated blocks. Verify the 250 ms file-call limit in the probe.
- Storage (`codex-sqlite/storage.md`),
  identity and SQL (`codex-sqlite/queries.md`),
  monitor prototype (`codex-sqlite/monitor.py`) and
  runtime boundaries (`codex-sqlite/design.md`) describe
  Codex CLI 0.179.0. Treat database names and columns as version-specific.
