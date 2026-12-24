# Codex owner trial

Codex CLI 0.180.0 delivered a real delegated child's interactive approval
request to the passive observer and another client in the same user and
trust boundary. This fails the trial's owner-only routing requirement.
In the initial trial the observer sent no decision and stayed connected
through teardown. In the follow-up it disconnected on receipt and the
parent's decline resolved the approval. The harness measured protocol
delivery. No visible prompts or competing decisions were tested.

## Reproduction

1. Start a Python standard-library HTTP server on a random 127.0.0.1
   port. Implement POST /v1/responses and reject authorization headers.
   Emit response.created, response.output_item.added and
   response.output_item.done for each scripted item, then
   response.completed with usage. Use unique response, item and call IDs.
   Dispatch by the synthetic user message and serve a final assistant
   message after the tool result.
2. Give Codex only PATH, HOME and CODEX_HOME with new temporary homes
   and a temporary working directory. Use the fixture provider from the
   [trial design](app-server-options.md). Start
   `codex app-server --disable plugins --disable remote_plugin --listen unix://PATH`.
   Repeat the comparison and pipe runs in a fresh user and network
   namespace with loopback enabled and CPU affinity 0–3. Verify server
   configuration with config/read and the resolved modelProvider on
   each thread/start before starting turns.
3. Use two independent AF_UNIX WebSocket connections. Verify the HTTP
   101 and WebSocket accept, mask client text frames, then send initialize
   with experimental API enabled and the initialized notification. For
   the observer run add a third connection which only issues inventory
   and metadata reads with includeTurns:false. Repeat with the observer
   absent. The bundled proxy started but gave no initialize response
   to newline-delimited stdio within ten seconds.
4. Start a read-only thread on A with on-request approval and user
   review. Script exec_command with require_escalated for a local marker
   write and a two-second sleep. For patch cases script exec_command
   with an apply_patch heredoc adding one synthetic file. Start a plan
   collaboration turn on B and script request_user_input with a
   two-option question. Wait for both requests and check flags before
   answering. Repeat for accept, decline and cancel on the command,
   accept and decline on the patch, and close A's socket for the final
   command instead of answering.
5. For a real child, script a Responses function_call with namespace
   multi_agent_v1 and name spawn_agent. Supply a synthetic message and
   agent_type worker. Read the child ID from the parent's
   collabAgentToolCall completion and compare parent and session IDs.
   Attribute notifications to their thread IDs. Repeat with inherited
   read-only and on-request settings and a child escalated command.
   Only the parent client sends a decline.
6. Start a separate control server with a separate home. Start one
   marker command on each shared owner and one on the control, then
   hold their next fixture responses. At 92 seconds read the shared
   threads and interrupt their turns from their respective owning
   clients. Release the control's response and confirm it completes
   independently. Close sockets, terminate process groups and remove
   temporary homes in cleanup.

## Real binary results

| Scenario | Observation |
| --- | --- |
| Concurrent root routing | Six paired trials per configuration. Each root prompt appeared once, only on its owner, even while the other root had a pending request. Zero root prompts reached the observer. Metadata showed waitingOnApproval and waitingOnUserInput on the respective roots when pending. Answered roots returned idle. |
| Command accept, decline and cancel | One of each per configuration. The execution marker was absent during approval and appeared only after acceptance. Decline completed the turn with a declined command. Cancel interrupted the turn with a declined command. |
| Execution evidence | An unprompted positive run had a process ID at item start and a separate marker during execution. A command awaiting approval was already inProgress with no process ID. The accepted command had a process ID at completion. Declined and canceled commands never showed a process ID or marker. Live execution evidence for approved work and structured test classification remain unverified. |
| Patch evidence | One applied and one declined patch per configuration. Both were initially fileChange/inProgress while the file was absent and approval pending. The accepted patch appeared on disk with a completed item. The declined patch remained absent with a declined item. Mid-application evidence remains unverified. |
| Child membership and event scope | One completed child per configuration. Metadata confirmed exact parent and shared session ID. Every connected client received six child item and turn notifications, three containing raw synthetic canary content. Unrelated clients received zero parent item or turn notifications for that sample. |
| Child approval | One pending approval with the observer kept connected and two baseline trials without it. Each connected client received one interactive request for the child. Only the parent-side client sent one decline per trial. A follow-up without the observer recorded one resolution notification on each owner connection, a single completed child turn and no execution marker. The resolution notices reflect delivery to both clients from that one submitted decision. The targeted disconnect repeat is described below. |
| Owner exit | One pending root approval per configuration. Around one second after the owner disconnected before deciding, the thread still showed active with waitingOnApproval. A freshly initialized client read the thread and received no replayed prompt. No marker appeared. Safe retirement from server metadata alone remains unverified. |
| Long quiet turns, interruption and separate control | One batch with two shared owners and an independent control. Three process-bearing command starts matched marker writes in about 315 ms from batch start. After 92 seconds with the next model responses held, both shared turns were active with empty wait flags. Both completed with interrupted status after their owners interrupted them. The control completed independently and was absent from the shared server's two loaded IDs. Ninety-second continuous item coverage and multiple simultaneous open items on one thread remain unverified. |
| Auto review | One escalation produced autoApprovalReview start and completion, a guardian warning and a declined command without a marker. Neither non-owning connection got a review notification or prompt. A substantive automated decision and corresponding wait transition remain unverified. |
| Plan and hooks | The fixture model did not advertise update_plan and produced no turn/plan/updated update for the attempted call. A temporary hooks.json with PreToolUse and PostToolUse produced zero hook summaries for one accepted and one declined command. This run did not establish stock TUI parity. |

## Anonymous-pipe delivery

Two disposable owner-driver processes each opened one app-server
connection and ran one marker command. Each had its own inherited
anonymous pipe and only its paired write descriptor. The coordinator
closed its copies of the write ends, assigned each read descriptor a
generation, and retired each on EOF. Each driver reduced incoming
notifications to one bounded JSON line with nonblocking writes and
closed its write end on overflow. The collector checked for the canary
and rejected unexpected keys.

The two streams delivered eight records, with median 0 ms and maximum
1 ms from driver observation to collector read at millisecond
resolution. The largest line was 270 bytes. Both streams gave a turn
start, item start, item completion and terminal turn in order, then EOF.
The trial retained IDs, fixed event/type/status enums, process-ID
presence, available event timestamps and monotonic observation time.
The summaries excluded payloads, paths, commands, output and request
IDs. Wait and plan reduction, two-pane sharing, time from receipt to
feed display, and production behavior after a disconnect remain
unverified by these runs. See the independent replay trial for
adversarial retirement and descriptor reuse.

The disposable Codex histories and protocol inputs handled raw synthetic
content. This report retains aggregate results only. Method allowlisting
on outgoing collector requests did not prevent the observer receiving
raw child payloads and interactive requests.

## Disconnect and single-owner follow-up

Repeat the child approval with three connections. Close the observer
as soon as it receives the request, before the parent answers. In a
separate comparison use the same script with two connections and no
observer. In both samples the parent sent one decline, the other client
received one request, the child completed and no marker appeared. The
parent saw its resolution 0.37 ms after submitting its decline with
the observer disconnected and 0.39 ms with the observer absent. These
are one timing sample per configuration.

Then connect only one owner to a fresh app server and repeat the child
approval with no observer or competing client. That driver received the
child request, sent one decline, observed a resolution and terminal
child turn, and verified the marker was absent. It reduced the parent
and child notifications and emitted them in a batch through an anonymous
pipe. The collector received eight canary-free records for two thread
IDs and EOF. The follow-up established single-owner command and
delegation feasibility from the owner's connection. It did not time
live delivery of child events. Two owners sharing a server still
received the same child request without an observer, and this trial
did not verify an ownership filter for that arrangement.
