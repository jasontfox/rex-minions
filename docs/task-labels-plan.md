# Task label delivery

After design and plan reviews, work in parallel to the [task label
contract](task-labels.md) on feature/task-labels. Preserve the v1 wire
shape. Serialize file-specific commits, pushes and remote checks.

1. The watcher builder owns watch.py, docs/feed.md and tests/test_watch.py.
   Inspect optional columns, replace nickname selection for rows and
   session roots, and exercise all source and privacy cases in the design.
   Own all test_watch.py adaptations, including nested and invalid paths,
   duplicate and long tasks, worker to Reviewer or Agent, generic names,
   nickname exclusion and absent path, role and nickname columns. Run
   Python discovery. Assert session metadata uses only the confirmed root
   final segment for nested paths, then role, then Main. Reject hierarchy
   and nickname leakage. Cover mixed-case agent, worker, default, subagent,
   unknown and separator-only slugs. For every generic, invalid or absent
   path, test confirmed root metadata with valid role (role), then absent
   or invalid role (Main). No uncertain root may supply a session label. Preserve branches on delivery failure
   and report the exact failed step.
2. The panel builder owns the Lua files and README.md. Format labels and
   search without changing full IDs. Allocate column widths from remaining
   space and keep headers aligned. Verify on disposable Rex.
3. The independent tester owns only tests outside test_watch.py. Build fixtures while
   the builders work. Adapt nickname-dependent expectations to task data,
   retain a real v0.3 reader and writer comparison, verify native frames
   at 24×6, 32×16, 60 and 80 columns, collision handling, readable search
   and raw slug search. Save a synthetic capture for Leaf.

Every Rex test including integration and delivery uses a separate disposable
server per invocation. Never target a live install. Report any watch-test
gaps to its builder.

After integration fix any failures, run python3 -B -m unittest discover
-s tests, sh tests/feed.sh, sh tests/block.sh and python3 -B
tests/picker_smoke.py, then check the diff. A delivery worker incorporates
any intervening main changes, reruns checks, opens one PR, verifies checks
and merge, tags the merge and publishes the next minor (v0.5.0 if free).
Verify the downloaded source against the tag and smoke-test it. Advance
the provisional live-detail version in the theme. No live rollout.
