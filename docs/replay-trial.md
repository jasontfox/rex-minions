# Replay trial

The scripted collector reduced overlapping operations, cleared stale coverage and
rejected delayed summaries from a retired pipe after Linux reused its read
descriptor. This was a disposable Python 3.15.3 fixture on CPUs 4–5. The host
reported Codex CLI 0.180.0. Only the version command used the Codex binary.
Neither the installed TUI nor an app-server owner supplied the replay events.

## Scripted operation evidence

| Case | Observed result |
| --- | --- |
| Denied and executed command | The denied proposal showed approval while pending and never became a running command. The positive case required a harmless subprocess to create a marker while still alive before the reducer admitted the command label. The fixture emitted no test-specific label. |
| Unapplied and applied patch | A proposed one-file change had no filesystem effect. The positive case admitted editing only after the fixture wrote and read back the expected file. |
| Overlapping work | Editing became the newest visible operation with one other item open. Completing it revealed the running command again. A duplicate start kept the original start time. Replaying a completed item did not reopen it. |
| Waits and plan | Approval, both waits, input and clear were exercised in sequence. Repeated approval preserved its first observation time. Plan counts progressed from one complete and one in progress out of three to two complete and zero in progress. |
| Terminal, interrupted and canceled turns | Terminal cleared the open items, plan and waits. Late completion and start events for that turn had no effect. A second turn reused the item ID and independently cleared on a synthetic interrupt. A canceled third turn cleared its approval wait and refused a late command start. |
| Redaction | Canaries were placed in prompt, title, arguments, path, command, output, diff, reasoning and plan text. They were absent from valid pipe summaries, the normalized file, stdout and stderr. The collector also rejected canaries injected directly into an unknown field or in place of a fixed action enum. |

The 28-event run exercised 21 canary-bearing events and seven events for the
interrupted and canceled turns. Approval and input are scripted flags. Their underlying
requests, automated review and prompt routing belong to the real owner trial.
The reducer ran synchronously. This test did not measure the two-cycle
production feed deadline, pane capture, inventory membership or CPU cost.

## Anonymous pipe evidence

The collector process spawned a fresh writer for each connection with only that
pipe's write end inherited. The collector closed its copy of the write end.
Writers emitted bounded JSON lines with nonblocking writes. The collector
accepted synthetic IDs, fixed event and action enums and small integer counts.
The synthetic timestamps came from the reducer clock and pipe freshness came
from the monotonic receive clock.

| Input | Observed result |
| --- | --- |
| Initial writer and replacement writer | The initial record activated coverage, then EOF cleared it. Both pipes reused the same read descriptor. The collector queued a decoded record with its original generation, opened the replacement, and rejected that record at dispatch before accepting the valid replacement summary. |
| Silent open pipe | A writer that held its side open without emitting a line caused coverage to expire after five seconds. In a separate wall-clock run, a writer sent one valid line and held the pipe open. Coverage expired after five seconds and remained recorded through 90.085 seconds of silence. |
| Malformed JSON, oversized line, unknown field, invalid enum | Each independent writer was rejected and its coverage retired. The oversized case exceeded the 4096-byte wire cap by one byte. |
| Overflow | Leaving the reader idle filled the real kernel pipe. The writer got a nonblocking write failure, closed the pipe and exited with fixture status 75. After draining to EOF the collector retired coverage. Overflow was detected independently at the writer, with the reader learning of closure at EOF. |

## Reproduction

Run the following sequence under `taskset -c 4-5 python3` in a temporary
directory. Use subprocesses with `close_fds` enabled and pass only the assigned
write descriptor to each writer with `pass_fds`. Close the collector's copy of
that write end immediately after spawn. Keep all temporary files outside the
repository and remove them after the subprocesses exit.

1. Feed one thread and turn synthetic start, end, plan, wait and terminal
   events in the table order. Give command, patch and tool items distinct IDs.
   Replay the patch start both before and after completion. Start a second turn
   with a reused item ID, terminate it and replay its start. Cancel a third
   turn while awaiting approval and replay a late command start. Assign fixed
   categories only after validating the separate command marker or file
   mutation. Use fixture clock values so elapsed and duplicate checks are
   deterministic.
2. Add a unique canary to every raw free-text field. Project each event onto an
   allowlist before serialization. Revalidate on read. Search normalized
   output and captured diagnostics for the canary. Inject an unknown field and
   an invalid enum separately into the pipe to verify rejection independently
   of writer-side normalization.
3. Create and destroy eight pipes in sequence. Use two valid writer processes,
   a silent writer that sleeps for six seconds, and separate writers for broken
   JSON, 4096 spaces plus a newline, unknown field, invalid enum and overflow.
   Use `readline(4097)` and reject records larger than 4096 bytes or without
   the newline. For overflow, stop reading until the writer encounters
   `BlockingIOError`, close the write end and require the EOF fallback.
4. Stamp each pipe with an increasing generation at connection time and retain
   that stamp in its decoded queue. Replay a queued record from the first pipe
   after the second opens on the same descriptor. Reject it at dispatch using
   the generation. Then dispatch the second pipe's valid record with matching
   thread, turn and item IDs and verify that it alone activates coverage.
5. For the long silence case, send one valid line over a new pipe and leave the
   writer open for 91 seconds. Start the receive clock at the valid line.
   After a five-second read timeout, clear coverage and confirm recorded mode.
   Confirm the pipe still has no record at 90 seconds, while the collector
   still renders recorded mode. Close the pipe and terminate and reap the writer.

This trial supports the fixture's event reduction and pipe lifecycle. The
supported client integration and live evidence gate depend on findings from
the other tracks.
