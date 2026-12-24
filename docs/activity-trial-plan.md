# Activity trial work plan

After design and plan review, run three independent disposable trials in
parallel on feature/activity-trials. Follow the [trial design and full
matrix](app-server-options.md) and increment 2 of [the theme](../NEXT-THEME.md).
Each worker owns a separate temporary harness and the named redacted
evidence note under docs/. Use only synthetic content, private profiles
and local fixture endpoints. Record exact reproduction steps, version,
sample sizes, results and missing evidence. Tear down in finally blocks.

1. The owner tester writes owner-trial.md. Drive two clients and control
   against real Codex and the scripted model. Compare passive and owner
   events, wait flags and prompt destinations with and without observer.
   Verify user questions, automated review, approval, completion and owner
   exit with no duplicate prompts, decisions or resurrected items.
   Test actual command execution, denial, cancellation and interruption,
   child membership and long quiet activity. Measure latency and record any
   unsupported scenarios. Check both the owner API and TUI or hook path.
2. The inventory tester writes inventory-trial.md. Verify socket framing,
   loaded IDs, session and parent mapping, control exclusion, disconnect
   and reconnect, incompatible server and 1/10/50 thread cost (p95 and CPU).
   Isolate measurement on reserved CPU affinity distinct from the other
   harnesses or run timed samples after their load stops. Record ambient
   contention and use per-process CPU. Compare with recorded fallback when observer coverage is lost.
3. The independent replay tester writes replay-trial.md. Exercise synthetic
   parallel operations, plan and wait changes, positive and negative
   command and patch evidence, redaction, EOF, timeout, overflow and late
   events. Test real anonymous pipes with a unique increasing generation
   per connection, checked at dispatch even after descriptor reuse.
   Label fixture-only results separately from real binary observations.

Serialize file-specific commits and verify pushes. After these tracks,
compare evidence against every matrix row, repeat recoverable failed
checks and record the decision and residual unknowns in the design.
If any required proof remains missing, keep the gate open, preserve
v0.4.0 and identify the missing capability. Otherwise record the exact
supported scope for increment 3. Run existing Python, feed, block and
picker tests and diff checks. Deliver research through one verified PR
without a feature version. Leave production unchanged.
