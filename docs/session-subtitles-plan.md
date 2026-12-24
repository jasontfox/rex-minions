# Deliver session subtitles

After both design and plan reviews, use feature/session-subtitles from
v0.5.1. The [design](session-subtitles.md) defines the layout and cases.
Run three parallel tracks on synthetic fixtures using a separate disposable
Rex server per suite. Serialize file-specific commits and verified pushes.

1. Renderer builder owns panel.lua, minions.lua and README.md. Register
   the subtitle style, remove the column layout, fit the scope and counts,
   budget complete pairs before optional spacing and retain the footer,
   keyboard behavior, pulse and age rules. Announce renderer commit to
   testers. Run the native suite after the fixture commit lands.
2. Layout tester alone owns tests/block_layout.lua and tests/block_smoke.py
   and their fixtures. Assert all design cases in deterministic and native
   checks. Check exact task and subtitle columns, bold and regular VT
   styles, #889db9, no detached alias, 16-character compact labels, no
   headings, unchanged age colors, phase and motion, ASCII, stale recovery,
   odd and even heights, divider and gap priority, scroll to the end,
   reload, resize, anchor retention and no removed metadata. Include
   24×6, 32×16, 60×16 and 80×24. Announce fixture SHA to both peers.
   Save wide HTML, compact and wide plain captures for Leaf.
3. Picker tester owns tests/picker_smoke.py and its fixtures only. Check
   duplicate labels, independent panes, old feeds, search, unassigned and
   scoped alias placement, and a full pair in a 24×6 selected view.
   Preserve finished outcomes and missing selection behavior. Verify
   v0.3 interoperability. Run on the branch containing both announced
   commits and picker edits.

Review captures and fix failures with each owner. A separate release worker runs
Python discovery, feed.sh, block.sh and picker_smoke.py serially on the
integrated head plus git diff --check. After all pass open one PR, verify
checks, merge and confirm the tree. Tag the verified merge with the next
patch v0.5.2 if available, publish on GitHub and compare downloaded source
against the tag. Smoke-test the downloaded native block. Preserve branches
on failure and resume at the failed step. Do not update the live install.

Fixtures live inline in each assigned test file, with no other shared
fixture edits. Layout tests must demonstrate a complete open pair at
24×6, inline and stacked scope/count headers with at most two lines and
no CODEX, outcomes and unavailable hints only on empty scopes, stale
last-read time and status, footer and keyboard behavior, and scroll
identity and clamping on resize or removal. Cover these in deterministic
and native tests as applicable. The coordinator inspects the colored
capture and opens it in Leaf in a new Rex tab before authorizing delivery.
