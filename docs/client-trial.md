# Stock Codex client trial

Codex CLI 0.180.0 can show interactive requests in the owning stock TUI
while a separate app-server reader checks wait flags. The trusted hooks
tested here bracketed some tool calls and did not resolve prompts. The
hooks did not establish when an approved command started, and the TUI
did not expose a verified per-thread, per-tool summary interface.

## Reproduction

1. Use the [trial provider and private-home setup](app-server-options.md)
   and the [scripted owner fixture](owner-trial.md). Run under
   `unshare -Urn`, bring up only loopback, and pin the harness to CPUs 4–5.
   Use a fresh temporary HOME, CODEX_HOME and workspace for each case.
   Give Codex only PATH, HOME and CODEX_HOME, plus a synthetic
   `TERM=xterm-256color` for the TUI pseudoterminal. Disable plugins and
   remote plugins. Verify the resolved provider and assert localhost
   requests to the fixture without an Authorization header.
2. Start a private Unix-socket server. Launch an untouched TUI with
   `codex --remote unix://<socket> --sandbox read-only --ask-for-approval on-request`
   or use `--no-daemon` in place of `--remote` for standalone runs.
   Drive each TUI through its own disposable pseudoterminal. For the
   shared-server wait checks, the observer initializes on that socket
   and uses `thread/loaded/list` and `thread/read` without subscribing.
3. In the opt-in runs only, add a user `hooks.json` in temporary
   CODEX_HOME for SessionStart, UserPromptSubmit, PreToolUse,
   PermissionRequest, PostToolUse, Stop, Interrupt and SessionEnd. Use a
   reviewed local command handler with a one-second timeout. Trust the
   fixture definitions in the startup prompt. The handler reads stdin
   and appends only an allowlisted event name, monotonic time and
   presence bits for named fields to a private fixture file. It exits
   successfully with empty stdout and stderr. For the baseline, omit
   the file entirely. See the [hooks guide](https://learn.chatgpt.com/docs/hooks).
4. Script an escalated shell call that writes a marker and sleeps two
   seconds. Check the marker while the approval is visible, then press
   Enter to accept or Esc to cancel through the TUI. Poll the marker
   during the sleep and compare to hook summaries. For input, enter
   Plan mode, script one `request_user_input` call with two options and
   complete the prompt. Compare the flags during and after the prompt.
5. For child routing, connect one stock TUI or two stock TUIs with no
   observer. Have the second TUI finish an independent turn first.
   Script `spawn_agent` from the first TUI, with the child requesting
   approval to create its own marker. Count prompts on each freshly
   allocated pseudoterminal, cancel from the parent's TUI and check
   that the marker stays absent. Close each PTY, kill the private
   process groups and remove the homes.

## Results

| Trial | Observed result |
| --- | --- |
| Remote stock TUI command approval | Four runs, one acceptance and one Esc decision each with trusted hooks and baseline. One visible prompt each and zero interactive requests at the passive reader. The reader saw `waitingOnApproval` while the prompt was visible and idle afterward. The marker appeared during the approved command's two-second sleep and stayed absent in both Esc cases. |
| Standalone stock TUI command approval | One trusted-hook acceptance and one Esc run reproduced proposal hooks before the decision and the same marker outcomes. Standalone TUI output exposes coarse pane state in this binary. Per-thread wait identity and item execution need an independent structured source. |
| Remote stock TUI user question | Two runs, one with hooks and one baseline. The owning TUI entered the question state once and continued after an answer. The reader saw `waitingOnUserInput` during the question and idle afterward and received zero interactive requests. |
| Child approval through remote stock TUI | One run with a single TUI and one with two independent owners, with no observer in either. The scripted child reached the provider once per run. Exactly one prompt appeared in the parent's TUI and zero in the unrelated TUI. Esc produced no duplicate prompt, and the marker stayed absent before and after it. |

In the shell trials, PreToolUse and PermissionRequest both arrived
before the prompt was shown and before the marker existed. An accepted
call produced PostToolUse and Stop after completion, while Esc
produced Interrupt in the trusted-hook cases. During the approved
sleep the marker already existed and PostToolUse had yet to arrive.
The TUI put a human-facing “Running” message on screen while the
approval was still pending. Neither the proposal hooks nor that
message establishes a running command.

The sampled tool hooks supplied a turn ID, tool name and tool input.
PreToolUse and PostToolUse supplied a tool-use ID, and PostToolUse
also supplied tool response. PermissionRequest lacked a tool-use ID.
None of these samples supplied a process ID, command actions, active
flags, approval ID or status field. The question produced pre/post tool
hooks, with the pending question visible through the TUI and the read
API. PermissionRequest cannot serve as a wait flag, since it precedes
the interactive prompt and provides no matching wait resolution event.

Both stock TUI modes emitted OSC 7501 coarse state transitions for
command approval. The remote TUI also emitted a distinct question
kind. These are terminal outputs for the pane. A startup hook-trust
prompt used the permission kind as well, and a child approval produced
a blocked state in the parent pane after the parent turn had finished.
The sampled output supplied no operation or runtime-thread identity
for those states. The trial did not establish a supported collector API
for those sequences.

The hook summaries were scanned for the synthetic canary and contained
none. The fixture deliberately placed that canary in command, prompt
and tool payloads. Raw event payloads and screen contents were used
only inside the disposable harness and did not become collector input.
The results cover these single-user, single-trust-boundary fixtures.
Stock patch application, automatic review, overlapped or long quiet
operations and delivery through the feed remain unverified by this
track. The stock TUI and hooks leave the operation-detail gate open.
