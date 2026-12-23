# Visual reference · implementation plan

Input is the reviewed PANEL.md. This increment ships documentation and a
browser study only. No runtime, generated data or dependencies are required.

1. In parallel, a builder owns panel.html and README.md and a tester owns tests/test_panel.py.
   README.md must explain sample-only scope, how to open both studies,
   the motion control and the limits of passive observation.
   Both use PANEL.md as the fixture contract. Keep
   the four sample threads and IDs fixed. Show labeled wide and compact
   views, phase-offset one-second four-step motion on three recent rows,
   quiet dots and a visible motion control. Browser reduced motion always
   suppresses animation. Use static markup and CSS with no network requests.
2. The tester uses Python standard library unittest to check fenced
   60, 32 and 24-column examples (single-cell symbols), IDs, count of
   six minimum rows and the documented states. Run from the root with
   python3 -m unittest discover -s tests. The tester can finish without
   the builder. Both commit only their paths and verify pushes.
3. After both finish the delivery worker reruns discovery and checks the
   final HTML against step 1 by source inspection. Coordinator verifies
   Leaf displays PANEL.md in the review tab. Any mismatch returns to its
   owner before release. Record browser rendering as unverified unless
   exercised. Merge the reviewed PR and tag v0.1.0 on the verified merge.
   Revert via PR if needed. No live settings change.
