# What is each agent doing?

**Research for [increment 2](../NEXT-THEME.md).** The original proposal
kept SQLite as the baseline and considered one local Codex app server
per user or shared trust boundary for participating clients, status
collection through a private connection, and verified owner events for
active operations. See the [trial decision](#decision-after-the-01800-trials)
for the outcome after isolated interoperability testing.

## Deployment boundary

Design for a single user or a single trusted group of clients on one
host. Everyone using that server may already see activity from the other
clients. No per-user authorization layer or session isolation is required
inside this boundary. For separate trust boundaries, use separate homes,
sockets and feed directories. The session picker remains a view filter.

Evaluate routing independently of data visibility. Receiving a copy of a
notification inside this boundary is acceptable. A server request that
expects an answer has different consequences. Minions must never answer,
consume, delay or duplicate an approval or user question. Distinguish a
request observed on the wire from a prompt actually rendered by a client.
Keep raw content out of the feed, diagnostics and captures.

## What the user would see

```text
 Atlas  91ad    Running tests       18s     Live
 Birch  bb50    Editing 3 files      6s     Live
 Cedar  fa32    Needs approval       9s     Live
 River  2d90    Last · Command      42s     Recorded

 Atlas · 91ad   Session 7a61                     Live
 Running tests · 18s                    2 open tools
 Plan  2/5 done                         1 in progress
 Last  File change completed                      23s ago
```

Fictional examples. Use **Enter** on a focused agent to expand or close
details, **Esc** to return. Up/Down moves focus and follows the viewport.
Retain the highlighted thread across reorders. The session picker takes
key priority. If a row ends, close its detail and keep the scope.
Never display unverified information just to fill the space.

| Evidence | Permitted labels | When evidence is missing |
| --- | --- | --- |
| Owner reports an active turn | Active, elapsed from known start | Last recorded category and age |
| Explicit wait flags | Needs approval, Needs input, or both | Unknown, never infer from silence |
| Matched in-progress command item | Running command, or Running tests for a verified test action | Last · Command |
| File-change item | Editing N files when actually applying, otherwise Proposed changes | Last · File change |
| Tool lifecycle | Searching, reading, delegating or using a tool if classified | Generic Tool |
| Plan update | Completed steps / total and in-progress count | Omit plan |
| Item completion or failure | Last outcome and age | No invented success |

Wait flags outrank operation labels and pause motion. A pending approval
is not proof a command started executing. For command labels require
positive execution evidence beyond a proposal, such as a validated
execution status transition. For tests require a conservative allowlist
of unambiguous structured actions. Never evaluate a command or print it.
Use “Active” when the operation is unknown. No inference from reasoning
content. For simultaneous items show the newest eligible action plus
the number of other open items. Separate operation duration, time since
a wait was first observed and age of the last record.

## Evidence and limits

Reviewed on this host using codex-cli 0.180.0, its app-server, proxy
and --remote help, and both ordinary and experimental JSON schemas
generated in a temporary directory. No server was started or attached
for this planning pass. The earlier local storage study covered 0.179.0.

- [OpenAI app-server guide](https://learn.chatgpt.com/docs/app-server)
  describes Unix-socket WebSocket transport, initialization, history reads,
  runtime flags, item lifecycle and client requests. A metadata read does
  **not** subscribe the reader. Loaded IDs refer to that server's memory.
  An extra process looking at the same SQLite files cannot establish
  ownership of another process's running tools.
- The local CLI accepts an explicit Unix socket for app-server listen
  and TUI --remote. The installed proxy exposes --sock for a stdio bridge.
  Prefer testing the bundled proxy first to avoid adding a WebSocket
  dependency. Verify framing, handshake and disconnect behavior. A socket
  endpoint is privileged. “Read-only” describes collector behavior, not
  an enforced authorization boundary on the server.
- The local v2 ThreadReadResponse schema includes sessionId, id,
  parentThreadId, status and historyMode. Active flags include
  waitingOnApproval and waitingOnUserInput. ThreadLoadedListResponse
  exposes data and nextCursor. ThreadTurnsListParams supports itemsView
  and paging. History can omit an open tool. ItemStartedNotification,
  ItemCompletedNotification and TurnPlanUpdatedNotification describe
  useful events. Neither generated client request set exposed a general
  thread/subscribe method. Do not infer passive delivery from schema names.
- [OpenAI hooks guide](https://learn.chatgpt.com/docs/hooks) documents
  pre/post tool hooks and their coverage limits. Hook handlers can
  influence work. This makes them an opt-in fallback requiring independent
  non-interference checks. The existing [feed contract](feed.md) stays
  available with every option.

## Options

| Path | Benefit | Cost or failure mode | Decision |
| --- | --- | --- | --- |
| Existing SQLite watcher | Covers persisted work in one home without client migration | May miss short turns, starts and waits | Always retain |
| Shared server and separate reader | One local inventory and runtime flags for clients using that server | Cross-client item visibility unproven, shared failure domain | First trial |
| Event mirror inside a participating owner | Sees the events that client actually receives | Requires an integration point in each supported client | Preferred source of operation detail if separate reader lacks it |
| Opt-in observation hooks | Could cover some standalone CLI tools | Partial lifecycle, deployment overhead and prompt-flow risk | Secondary experiment only |

An owner mirror is a small adapter in a client we control that copies
only safe facts from its existing event dispatcher. The stock TUI has
no verified mirror extension here. Do not assume a proxy pointed at the
daemon intercepts other clients. If no owner integration is available,
test hooks in isolation or leave the item-detail gate open. Avoid
modifying the stock TUI, intercepting client traffic or resuming threads.
A separate stdio server per panel would miss independent owners and
multiply collectors. A network-wide server adds unnecessary trust and
availability risks for this single-host release.

## Proposed observation path

1. Start with an explicitly configured socket in a user-owned 0700
   directory on the Rex server host. Validate ownership and socket access.
   Keep any managed daemon opt-in. No public listener, remote control or
   credential forwarding. Only new consenting clients choose the common
   endpoint. Do not interrupt, restart or migrate existing sessions.
2. One watcher-owned adapter initializes its connection and pages
   thread/loaded/list. Query thread/read with includeTurns=false for
   newly loaded IDs and refresh status on a bounded rotation. Begin
   with a two-second inventory, four concurrent reads maximum, a
   one-second request deadline and a five-second per-thread freshness
   budget. Mark overflow as recorded when deadlines cannot be met.
   Measure p95 latency and CPU at 1, 10 and 50 loaded threads before
   settling the limits. Keep adapter stalls off the SQLite polling path.
3. Allowlist observation requests. Never issue start, resume, fork,
   unsubscribe, input, interrupt, approval or settings calls to manage
   another client's thread. Advertise no request-handling capabilities.
   If interactive requests reach the observer, shut off that path and
   fail its routing trial. Verify behavior with and without the observer.
4. Reconcile using feed identity and full thread ID, validating session
   and parent against matching owner metadata. A confirmed runtime session
   may resolve an uncertain root. Surface conflicting confirmed mappings
   as unresolved. Key observations by connection epoch, thread, turn and
   item ID. Ignore duplicates and late completions for prior turns.
   Reconcile events arriving during enumeration. Keep per-item starts,
   clear them on completion or terminal turn, and never revive a closed
   item on replay. Reconnect with bounded backoff and a new epoch.
5. Normalize at ingress into fixed action labels, flags, IDs, counts
   and timestamps. Discard raw fields including prompts, plans, titles,
   arguments, paths, commands, output, diffs and reasoning before logging,
   buffering or writing. Never log raw RPC payloads on errors. Keep
   ephemeral work excluded by default. A new major dependency needs
   confirmation. No raw-transcript cache or new network API.
6. Keep a single atomic activity.json writer. Preserve v1 recorded rows
   and count for old readers. Add a bounded optional runtime section
   keyed by thread with its own observation time and coverage, keeping
   the 1 MiB limit. A new reader unions confirmed running rows even if
   history lags, deduplicates and suppresses superseded recorded work on
   a confirmed terminal event for that turn. Never suppress unrelated
   sessions on a local idle or notLoaded response. A stale adapter drops
   live claims immediately on disconnect or after five seconds without
   fresh evidence. Revert to labeled records. A failed whole feed keeps
   the existing frozen-row warning. Drop enrichment before base rows.

## Trial and decision record required before implementation

Use disposable local profiles, synthetic tasks and a scripted fake owner
for replay, followed by a real two-client trial on the supported binary.
Observe a standalone third client as a negative control. Compare the
same fixture with the observer disconnected. Retain redacted results only.

| Scenario | Pass condition |
| --- | --- |
| Two clients, child and separate control | Exact session membership and per-source coverage, no fabricated live control |
| Long task, overlapping operations, no activity for 90s | Correct current operation where verified, no frozen pulse on stale evidence |
| Approval, denial, cancellation, user question and automated review | Requests stay with the owner, flags clear, no duplicate prompt or decision |
| Completion, interrupt, client exit and reconnect | No duplicate rows, stale live claims or late item resurrection |
| Expired socket, incompatible protocol, 50 loaded IDs | Recorded mode still updates, latency and uncovered IDs reported |
| Redaction canaries in raw payloads | No canary in files, logs, pane capture or diagnostics |

Record tested versions, which clients were changed, the observation stream
actually received, status freshness, operation latency, CPU, the approved
field list, limitations, migration and rollback. Require the demonstrated
operation to appear within two healthy one-second feed cycles after the
collector receives it. Verify two panes share one collector. If a trial
cannot be run, mark its claim unverified and do not advertise it.

## Isolated trial design for v0.4.0

Keep the [picker identity contract](session-picker.md) unchanged.
The decision concerns what a user can observe with the installed
Codex 0.180.0 clients. Test the bundled proxy against an explicit
private Unix socket. If framing differs, use a local Python socket and struct implementation of a masked RFC 6455
WebSocket client. Start two independent owner connections and a passive
observer, plus a separate control server and home. Compare with a run
without the observer. Use fresh temporary HOME and CODEX_HOME, no inherited
credentials, local scripted model responses and harmless synthetic tasks.
Keep model traffic on loopback. The real Codex binary must execute the
turns. Test clients may start and respond to their own tasks only.

Separate three kinds of evidence. A loaded thread establishes inventory.
A passive read can establish status only for the returned observation.
An owner notification establishes detail only for that client. An event
seen by a custom test owner does not prove that an existing TUI exports
it. Require a supported participating client path that can safely emit
the reviewed fields to the collector, plus the trial matrix above, before
authorizing implementation. No changes to installed clients. If a path
fails, retain SQLite and document exactly what is missing. Preserve
redacted aggregate measurements and reproducible trial instructions.
Never publish payloads or local identifiers. Stop all trial processes
and remove temporary homes even on failure.

The participating client candidate is a new opt-in app-server API client
that starts its own thread and turn and reduces its incoming notifications
before emitting a private summary. Test that path directly with an owner
driver. Separately test the bundled TUI or supported hooks for equivalent
coverage. Record unavailable fields if no supported integration exists.
Never intercept another client's connection.

| 0.180.0 input | Retain and verify against the scripted task |
| --- | --- |
| thread/read thread.id, sessionId, parentThreadId, ephemeral | Match owner IDs and control exclusion, discard ephemeral |
| thread.status or thread/status/changed status.type and activeFlags | Map active and wait enums only, compare first observed monotonic wait time and flag removal with owner request and resolution |
| turn/started and turn/completed turn.id, startedAt, status | Compare elapsed seconds with fixture clock, clear all operations on terminal status |
| item/started and item/completed threadId, turnId, item.id, startedAtMs, completedAtMs | Pair by epoch and IDs, compare duration and open count with overlapping operations |
| item.type, status, processId, commandActions | Require a running process validated by a fixture marker for execution, never infer a test from raw command text. Omit test labels unless structured actions prove the classification |
| fileChange status and changes length | Compare with actual mutation timing, retain only count and proposal state unless application is proven |
| Tool item type and status | Fixed category only, check start and end, discard tool arguments and results |
| turn/plan/updated plan[].status | Count by enum, compare against scripted transitions, discard text |

Pair denied command and unapplied patch proposals with executed command
and applied patch cases. Verify the former never emit running or editing
labels. The positive cases require independent marker and file evidence
during the operation before permitting any corresponding live label.

In each temporary config.toml use the following provider, substituting
the port assigned to the fixture's 127.0.0.1 listener. Pass only PATH,
HOME and CODEX_HOME to Codex. Check the resolved provider and listener
before turn/start. Abort on mismatch or unexpected authorization headers.
The fixture serves POST /v1/responses with Responses API SSE events.

```toml
model_provider = "fixture"
model = "gpt-5.4"
[model_providers.fixture]
name = "Fixture"
base_url = "http://127.0.0.1:PORT/v1"
wire_api = "responses"
requires_openai_auth = false
```

For owner delivery, the disposable coordinator launches each participating
driver with its own inherited anonymous pipe to a test collector. Only
the collector retains the read end and only its paired driver retains the write end. Close all duplicates in the coordinator and unrelated children. Emit one
bounded JSON line (at most 4096 bytes) per summary, restricted to the
validated IDs, fixed enums, timestamps and counts above. Use nonblocking
writes, closing on overflow. Reject malformed records, scope epochs per
pipe and discard coverage on EOF or timeout. No replies or request IDs
cross this channel. Verify summary arrival, canary exclusion and disconnect
independently from the observer. This tests opt-in owner integration only.
Each driver serves exactly one app-server connection. On disconnect
retire its pipe and epoch, discard queued summaries, and start a fresh
driver with a new pipe for the next connection. Test delayed delivery
from the retired pipe and require it to have no effect.

## Decision after the 0.180.0 trials

**Follow-up, 24 December 2026.** The [ACP feasibility trials](acp-feasibility.md)
tested a read-only adapter beside stock Codex clients and a participating
ACP owner. Replay missed live command activity, and the owner could see
an active tool before the user approved execution. The decision stands.

Keep SQLite as the shipped source. The activity-detail gate stays open.
A shared trust boundary is sufficient. No multi-user segmentation is
needed. The missing capability is a supported stock-client stream that
identifies a running operation, distinguishes proposals from execution
and preserves prompt ownership, including delegated turns.

- [Inventory](inventory-trial.md) verified session and parent identity,
  active status, loss of coverage and recovery. At 50 loaded IDs the
  measured p95 cycle was 19.45 ms. Root operation events were missing.
  The private socket was usable through direct WebSocket framing.
- [Owner API](owner-trial.md) verified root operations in a custom driver.
  Child requests reached every connection, including the passive reader.
  This disqualifies that reader under the observation rule above. Closing
  it immediately still allowed one owner decision. The single-owner pipe
  delivered reduced child records in a batch. A custom driver cannot
  export events from an existing TUI. A pending request also outlived
  its owner without replaying to a new connection.
- [Stock clients](client-trial.md) showed one child approval in the
  parent TUI and none in the other TUI without an observer. Protocol
  broadcast did not imply duplicate prompts in this test. Trusted hooks
  and terminal state lacked reliable execution and item identity.
- [Replay](replay-trial.md) verified safe reduction, redaction and
  retirement on disconnect and timeout with fixtures. Live overlapping
  operations, plan updates, automated review, application timing and
  two-pane live delivery within two cycles remain unproven.

Reopen with a supported owner event integration or an observation mode
that can exclude interactive requests and deliver root item transitions.
Repeat the uncovered matrix and compare prompt behavior before enabling
runtime collection. Do not infer execution from a tool proposal.
