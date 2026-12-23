# Minions · Codex activity in a Rex block

**Execution authorized · visual design passed independent review at f87ac5b. The coordinator selects the 60-second window and five-second timeout for this iteration. Human feedback remains welcome.** The first release should answer
which agents have recent recorded work, which session each belongs to and
how old the evidence is. Open one native Rex Lua block anywhere on the
host. Include every session in one configured Codex home, across projects,
Rex sessions and launches outside Rex. No session picker, pane mapping,
hook setup or changes to Codex. Anyone who can view the pane can read
its metadata.

## 1 · Settle the visual treatment

**Depends on** the Rex grid and the available Codex metadata. Drafts are
ready in [PANEL.md](PANEL.md) and the [animated sample](panel.html).
The samples use fictional data and fixed ages for comparison.

- [ ] Review the wide table, narrow list, quiet section, empty and degraded
  screens in Leaf. Check the four-frame pulse, static mode and glyph fallback.
- [ ] Confirm the tradeoff between long silent tasks and abandoned turns.
  Start with a 60-second recency window and a five-second feed timeout.
  A passive reader can miss short or unpersisted turns and cannot verify
  process liveness, current tool execution or pending decisions. If continuous
  motion throughout silent work is essential, validate a runtime event
  source from each owning client before promising that coverage.
- [ ] Record the selected treatment and thresholds. Completion requires
  distinguishable agents from two sessions, readable ages and a visible
  difference between quiet work and a failed feed without relying on color.

Execution authorized separately. Track visual feedback independently.

## 2 · Build the read-only feed and shared Lua model

**Depends on** 1 and a verified project repository and integration branch.
Target Rex Server
1.1.0-preview.3, API 65. Check the actual server in a disposable environment
before copying preview.2 examples. First probe timer-driven rex.fs reads,
JSON decoding, a clock suitable for freshness checks and reload behavior.

- [ ] Adapt the research monitor into one Python standard-library watcher
  per configured home. Start it explicitly on the block host, independently
  of panel lifetime. Respect CODEX_HOME and CODEX_SQLITE_HOME with explicit
  path overrides. Document start and stop. Avoid a daemon installer or
  third-party dependencies.
- [ ] Open state_5.sqlite and thread_history_1.sqlite with mode=ro and
  query_only. Check columns, keep WAL reads short, release cursors before
  sleeping and never migrate, checkpoint or use immutable mode. Poll once
  per second. Compare data_version on each persistent connection, reopen
  on file replacement and retry transient failures with capped backoff.
- [ ] Choose the highest rollout ordinal per thread **before** filtering
  for inProgress. Include archived open turns and active children even
  after their parent finishes. Join state by full thread ID. Keep orphan
  history rows with unknown metadata. Missing history proves nothing.
  Use the latest item by ordinal for its type and completion time, falling
  back to turn start. Normalize milliseconds and seconds to UTC seconds.
- [ ] Resolve groups via spawn edges and validated root session_meta headers.
  Bound the first line to 1 MiB, enforce resolved paths under sessions or
  archived_sessions, verify thread ID and cache successful lookups.
  Mark cycles, missing ancestry and ambiguous Guardian links uncertain.
  Never merge by cwd, nickname or prefix. Use full IDs internally and
  extend colliding display abbreviations or assign distinct compact aliases.
- [ ] Atomically replace one private JSON file in an owner-only runtime
  directory per home (directory 0700, file 0600). Publish a heartbeat
  even on unchanged successful polls. One writer, many readers. Keep
  only schema version, last successful sample time, health code and rows
  with thread, turn, session, confidence, optional safe nickname/role,
  last item category and activity time. Sanitize controls and bound labels.
  Exclude prompts, titles, paths, arguments, reasoning, logs and outputs.
- [ ] Keep Lua shared code small. Validate snapshots, reconcile by full
  thread ID, derive age, group ordering and phase, and format safe labels.
  An empty successful snapshot clears all rows. A failed, malformed,
  incompatible or expired one retains the last good rows under a warning.
  Unknown or future timestamps must never animate indefinitely. Recompute
  age locally even without a new file. No disk access in draw.

**Completion checks** · Run synthetic SQLite fixtures and Lua contract tests
in parallel against the same examples. Cover two simultaneous sessions
with colliding prefixes, nested and reused agents, superseded unfinished
turns, missing headers, overlapping items, clock skew and all terminal
statuses. Exercise WAL contention, replacement, unsupported schema,
watcher death and recovery. Inspect files and logs for sensitive content.
Measure poll duration on a store comparable to the 872-thread sample.
Verify two readers share one watcher and unchanged data stays fresh.

## 3 · Ship the first non-terminal block

**Depends on** 2 passing the contract and Rex compatibility checks.

- [ ] Register a plugin in a sample init.lua and declare
  local.minions.activity with rex.block_type in its module. No shell
  or PTY in the panel. Initialize optional preferences only when absent.
  Keep motion preference in self.state and rebuild rows, scroll position
  and timers in self.cache on create. Prevent duplicate timers on reload.
- [ ] Read snapshots outside draw once per second. Use one 250 ms timer
  per panel while recent rows are visible and motion is enabled. Offset
  the four frames by stable thread identity. Stop scheduling animation
  on quiet, stale, empty or disabled views. Redraw from cached data only.
  Use actual frame dimensions, bounded visible rows, arrow scrolling and
  the m toggle. Keep counts global even when scrolled.
- [ ] In parallel, prepare disposable-server tests based on smoke.sh.
  Check config, wait for flavor availability, create with explicit targets,
  send keys and compare plain and VT captures at 80×24, 32×16, 24×6 and
  below minimum. Verify independent moving rows over successive frames,
  still quiet rows, reduced motion, scrolling, resize, reload and closure.
- [ ] Replay start, item, silence, resume and completion across two sessions.
  Verify updates within two healthy polling intervals, immediate stop on a
  received terminal snapshot, stale warning by the next tick after timeout,
  recovery without reopening and no animation-driven database queries.
  Confirm one real multi-session run with consent on a private test host.

**Completion checks** · Pass the above tests, verify the pane flavor and
client rendering, document install, watcher lifecycle, compatibility,
privacy, limitations and removal. Verify the released package on a clean
test server without changing the user's active configuration.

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
