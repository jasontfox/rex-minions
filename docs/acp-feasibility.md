# Can ACP show what a Codex agent is doing right now?

**Decision · 24 December 2026 · Keep the SQLite watcher.** An ACP client
that runs a Codex conversation receives useful live activity and approval
signals. A second, read-only client watching the same Codex home did
not receive those signals in time to use them. In **113 reads during
verified command execution, zero returned a tool update**. Polling faster
would not address the missing evidence.

Keep [detailed activity](../NEXT-THEME.md#2--decide-how-to-observe-detailed-activity)
blocked. There is no compelling optional ACP integration for the existing
Rex and Codex workflow yet. No changes to the deployed block, watcher,
Codex configuration or dependencies are required.

## Three ways to connect

| Path | What Minions could learn | Decision |
| --- | --- | --- |
| Read a session owned by the stock TUI, CLI or another ACP client | Stored conversation and tool history, including child history. No reliable current operation or wait reason. | Keep the existing recorded feed. |
| Resume the active session from a second adapter | Both stock owners tested held the writer lock. | Never use resume, load or takeover for monitoring. |
| Receive summaries from a cooperating ACP client that already owns the conversation | Per-call changes, root and child identity, session state and requests for action. A proposed command can already look active. | Worth revisiting if an ACP client becomes part of the workflow. It would cover only its own sessions. |

The [ACP organization](https://github.com/agentclientprotocol) maintains
the [protocol](https://agentclientprotocol.com/get-started/introduction)
and the [Codex adapter](https://github.com/agentclientprotocol/codex-acp/).
The usual local connection runs JSON-RPC over the agent's standard streams.
[Codex ACP starts its own Codex app server](https://github.com/agentclientprotocol/codex-acp/blob/v2.17.0/src/CodexJsonRpcConnection.ts#L37-L84).
Starting one beside Minions creates a separate connection. It does not
join the stream between an existing terminal and its Codex server.

ACP v2 defines [session setup and resume](https://agentclientprotocol.com/protocol/v2/session-setup),
[tool updates and permission requests](https://agentclientprotocol.com/protocol/v2/tool-calls)
and [child sessions](https://agentclientprotocol.com/protocol/v2/subagents).
The adapter adds [`_session/read`](https://github.com/agentclientprotocol/codex-acp/blob/v2.17.0/docs/session-read.md)
for read-only history. Its cursor follows recorded changes. The contract
explicitly excludes live state and live child subscriptions. That limit
also appears in the [upstream snapshot checked after the release](https://github.com/agentclientprotocol/codex-acp/blob/75dccc14b476b955c768450f7e635619d5131bae/docs/session-read.md#replay-behavior).
The separate [AIR list subscription](https://github.com/agentclientprotocol/codex-acp/blob/v2.17.0/docs/air-extensions.md#session-list-subscription)
publishes changes to session rows. Its documented fields do not identify
an executing tool. We did not negotiate AIR extensions.

## What happened in the trials

Used real Codex CLI **0.180.0**, Node **26.15.1** and the published
[`@agentclientprotocol/codex-acp` **2.17.0**](https://github.com/agentclientprotocol/codex-acp/tree/bcbec20f3f0e80a5d4aa5d56e0726633705e7d9b)
with ACP **v2** on Linux. Only model responses were scripted. A harmless
command wrote a start marker, slept six seconds, then wrote an end marker.
The two files gave an independent check of execution. The reader never
answered a request. Only the disposable owner made approval decisions.

| Experiment | Observation |
| --- | --- |
| Stock `codex exec --json` | The CLI reported a command start at 1.35 s and completion at 7.22 s from harness launch. The reader first saw the tool at 7.66 s, already completed. |
| Stock TUI on a pseudoterminal | The reader got the completed command after the end marker. In the output variant the command printed at start and midway. Replay delivered output after completion. |
| Second adapter attempting `session/resume` during execution | Both CLI and TUI trials returned JSON-RPC `-32600`, reason `thread_active_writer`. The original command finished in each case. |
| TUI approval and cancellation | A single visible prompt appeared in each trial, including the cancellation control without polling. Enter allowed both markers. Escape produced neither. The reader received no approval request and replayed a failed tool after cancellation. |
| ACP owner, ordinary command | The owner saw `execute` with `in_progress` and later `completed` under the same tool-call ID. The reader saw only the completed tool. |
| ACP owner, approval held for about three seconds | The owner saw both terminal creation and `in_progress` **before approval**. It then saw `requires_action` and one permission request. Allowing and rejecting both returned the session to `running`. Only acceptance produced markers. Rejection produced a failed tool. |
| Delegated work | The owner saw a child announcement, the child's live tool and its terminal outcome. Child approval was addressed to the child on the owner's connection. The reader got no approval requests. |
| Child replay while the parent had finished | **12 of 12 full reads** during the child's marked sleep reported the child as `idle` with stop reason `cancelled`. Subsequent history showed completion. Incremental replay also produced a false cancellation. |
| Reader restart and cursor recovery | One replacement reader continued from a saved cursor and got the final result. In a separate child approval run a cursor became invalid after completion. A new read from the start recovered the result. |
| Discovery | Standard `session/list` returned session ID, working directory, title and update time in the tested workspace. None identifies a running operation. A just-created session sometimes returned `-32002` before its history became readable. |

**Measurement scope.** The counted matrix used 13 polling runs of 26
requests each, plus two cancellation controls with no history requests.
There were 338 read attempts, including startup and recovery. Count a
read as occurring during execution when the start marker existed and the
end marker was absent at response time. This yielded 17 full reads and
96 cursor reads. Their respective median round trips were 19.2 ms and
4.8 ms. These are small local fixtures, with some runs concurrent.
They do not predict throughput for many sessions or long histories.
The 113 samples are repeated observations, not 113 independent commands.

| Owner and variants | Polling runs | Reads during execution | Live tool updates in those reads |
| --- | ---: | ---: | ---: |
| Stock CLI, with and without a separate resume attempt | 2 | 23 | 0 |
| Stock TUI, resume, allow, cancel and output with reader restart | 4 | 30 | 0 |
| ACP root, output, allow and reject | 3 | 24 | 0 |
| ACP child, cursor, full replay, allow and reject | 4 | 36 | 0 |

The two additional controls repeated TUI cancellation and ACP root
rejection with the reader initialized but no history calls. The TUI
showed one prompt and the ACP owner received one request, respectively.
Neither control produced execution markers.

## Implications for Minions

- **Execution.** A tool status, terminal creation or return to `running`
  alone would give false positives. The [command reporter](https://github.com/agentclientprotocol/codex-acp/blob/v2.17.0/src/tool-calls/reporters/CommandReporter.ts#L175-L200)
  constructs its start record without the Codex process ID. The observed
  owner tool updates lacked that field. Never infer “Running tests” from
  command text or start an execution timer at approval time.
- **Waits.** A cooperating owner can distinguish an outstanding permission
  request from generic action required. Neither passive replay nor a failed
  tool identifies the user's decision. The [status mapping](https://github.com/agentclientprotocol/codex-acp/blob/v2.17.0/src/tool-calls/reporters/ToolStatus.ts)
  combines several terminal outcomes. We did not establish live user-input,
  automated review, plan progress, patch application or overlapping-tool
  coverage. No production client or logged-in account was exercised.
- **Identity.** The adapter [uses Codex thread IDs](https://github.com/agentclientprotocol/codex-acp/blob/v2.17.0/src/CodexAcpClient.ts#L1110)
  as ACP session IDs. In fresh fixtures the root matched the rollout
  session ID. A child had its own thread ID and shared the root's session
  ID. Keep Minions' existing Codex session filter. Join by verified thread
  and ancestry, then correlate calls within the emitting session. A child
  ACP ID must not replace the root selection.
- **Ownership and data.** Even within one trust boundary, Minions must
  never handle prompts or delay the owner's traffic. Replay included
  message content, working directories, command inputs and output.
  Avoid forwarding transcripts, raw tool objects, paths or identifiers
  intended only for correlation into the display or logs.

## Reproduce the decisive checks

1. In a temporary directory install the adapter with
   `npm install --ignore-scripts --omit=optional @agentclientprotocol/codex-acp@2.17.0`.
   Point `CODEX_PATH` at the installed Codex 0.180.0 executable. Use
   separate temporary HOME, CODEX_HOME and workspace per run. Share that
   run's home only between its fixture clients. Start with an empty
   environment except for paths, fixture settings and the TUI's TERM.
   Use an isolated Linux user and network namespace with loopback up.
2. Follow the [local Responses fixture](owner-trial.md#reproduction) and
   [provider configuration](app-server-options.md#isolated-trial-design-for-v040).
   Use `MODEL_PROVIDER=fixture`, disable plugins and reject authorization
   headers. Respond to the scripted turn with an `exec_command` function
   call using `touch started; sleep 6; touch ended` and a 10 s yield.
   Return a final message on tool completion. For the output variant,
   print at the start and between two three-second sleeps.
3. Start a separate `node_modules/.bin/codex-acp` reader over stdio.
   Send the following newline-delimited requests one at a time.
   Check `_meta.sessionRead.supported` on initialization. Substitute the
   root thread ID and last successful cursor. Consume notifications until
   each matching response, recording only elapsed time, event types,
   statuses, presence bits and counts. Handle missing startup history by
   retrying from the start. Discard a failed replay before resynchronizing.

   ```jsonl
   {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":2,"info":{"name":"fixture","version":"1"},"capabilities":{}}}
   {"jsonrpc":"2.0","id":2,"method":"_session/read","params":{"sessionId":"ROOT","replayFrom":{"type":"start"}}}
   {"jsonrpc":"2.0","id":3,"method":"_session/read","params":{"sessionId":"ROOT","replayFrom":{"type":"cursor","cursorId":"CURSOR"}}}
   ```

4. Use `codex exec --json --skip-git-repo-check -s workspace-write`
   with the synthetic prompt and closed stdin, or run the stock TUI
   with `--no-daemon --no-alt-screen -s workspace-write -a on-request`
   on a pseudoterminal. Identify the root from the CLI event or synthetic
   rollout header. In the owner variant use a second adapter with
   `session/new` and `session/prompt`. Poll about every 500 ms. Compare
   owner events and reader updates against both markers. Test resume
   only from a third disposable connection, never against a real user.
5. For approval runs use `require_escalated`, an on-request policy and
   human reviewer. Allow once or cancel on the owner. For delegation
   emit `spawn_agent` in the advertised `multi_agent_v1` namespace with
   fresh context. Finish the root while the child runs the marker
   command. Repeat using only full reads to rule out cursor caching.
   Stop the processes and remove the temporary homes and captures.

## When to reopen the decision

Revisit if a stock client offers a supported non-interactive subscription
or a participating ACP client can export a small, redacted event stream
without placing Minions between the client and adapter. Require a reliable
post-approval execution signal, truthful child state and owner-only
interaction in both control and observed runs. Repeat the [remaining
activity checks](app-server-options.md#trial-and-decision-record-required-before-implementation)
before planning delivery. Drop live claims on disconnect and retain the
existing recorded view for all uncovered sessions.
