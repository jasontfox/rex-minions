# Activity icon implementation

After both reviews pass, run these tracks in parallel on feature/activity-icons
from v0.5.0. Follow the [icon design](activity-icons.md) including its
glyph table, thresholds and layout rules. Use independent disposable Rex
servers and synthetic data only. Serialize commits and verified pushes of
assigned files. No production changes.

1. Panel builder owns panel.lua and README.md. Replace the row renderer,
   simplify capacity to one line per task, align headings, remove elapsed
   times except stale diagnostics and document the legend and controls.
   Keep the existing model, styles, block API and timer behavior. Run
   native smoke checks when the layout tester signals fixture readiness.
2. Layout tester owns tests/block_layout.lua and tests/block_smoke.py.
   This tester alone updates fixtures in both files and notifies the
   panel builder and picker tester when ready. Check every glyph and ASCII variant for aligned task starts in native
   captures and confirm actual VT colors. Test ages 0, 15, 16, 60, 61,
   unknown, future, stale, error and recovery, including motion off.
   Exercise four pulse frames, scroll anchoring, reload and 24, 32, 60
   and 80 columns. Check absent thread IDs, numeric ages and action text.
   Assert stable icons across pulse frames, blank pulse on stationary,
   quiet, stale and error rows, correct quiet grouping, no last-record
   text on rows, no elapsed time in normal headers, and retained last-read
   time in stale diagnostics. Save synthetic wide and compact frames and a styled HTML capture for
   Leaf. Keep stale checks reliable on unseen frames.
3. Picker tester owns tests/picker_smoke.py. Replace visible thread ID
   assertions with distinct tasks, session aliases, counts and outcomes.
   Preserve duplicate labels, independent filtering and v0.3 interoperability
   checks. Own all picker fixtures. Assert no elapsed time in open and
   recent picker entries or finished scopes. Run on integration.

After all tracks finish, fix failures with the owning worker and run
Python discovery, feed.sh, block.sh and picker_smoke.py serially, plus
git diff --check. Review the captures. The delivery worker opens one PR,
verifies checks and merge content and publishes an annotated next patch
tag v0.5.1 if available for this presentation change. Verify the downloaded
archive against the tag and smoke-test on disposable Rex. Preserve branches
and report failed steps if blocked.

The layout tester announces the fixture commit SHA once both files include
the new assertions. Run dependent checks on the combined feature branch
containing that revision and the panel edits. Include picker edits before
the final picker run. Assert the exact design sequences at each tick plus
phase offset modulo four in both glyph modes. Only valid recent healthy
rows with motion enabled may pulse. Check blank pulses for missing,
unknown, invalid and future times and resumption after healthy recovery.
Keep internal IDs for anchor fixtures. Assert visible task rows exclude
thread aliases and numeric ages while retaining session and uncertainty.
