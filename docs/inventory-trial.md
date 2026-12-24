# Codex app-server inventory trial

Codex CLI 0.180.0 on Linux. The shared-server observer found loaded threads
and read runtime status through a direct Unix-socket WebSocket. In the
root-only fixture it received thread-level status changes without joining
the owners' turns. The observer received no turn or item lifecycle messages
in that fixture's completion window. The [owner trial](owner-trial.md)
separately observed delivery of child lifecycle messages and approval
requests to the observer.
The separate SQLite reader continued to update after loss of observer
coverage.

## Transport and scope

The bundled `codex app-server proxy --sock PATH` produced no stdout reply
within five seconds when sent a newline-delimited JSON-RPC `initialize`.
The successful driver connected directly to the explicit Unix socket with
`GET /`, `Host: localhost` and RFC 6455 upgrade headers. It checked HTTP 101
and the accept value for its random key, sent masked client text frames, and
read unmasked server text frames. Both short and extended payload lengths
worked. Further proxy framing modes were outside this check.

Each API client initialized with only `clientInfo`, sent `initialized`, and
then used its own connection. The observer used only `thread/loaded/list`
and `thread/read` with `includeTurns: false`. Two owners started one
persistent thread each on the shared server. A third owner started a
persistent thread on a separate server with a separate home. Both shared
threads and the separate control thread were active simultaneously with
their model responses held open. The observer's loaded set contained
exactly the two shared threads and one extra ephemeral thread started by
an owner. The ephemeral thread's metadata held `ephemeral: true`.
An explicit read for the known control ID returned JSON-RPC error
`-32600`. The control's own connection could read it as active.

The observer saw `thread/started`, `thread/status/changed`, and
`remoteControl/status/changed` while the shared turns ran. It read both
owners as active. Closing it and creating a new connection retained the
same inventory and active statuses. No old thread or item events replayed.
When one owner completed, the new observer saw `thread/status/changed`
and read that thread as idle. In that completion window it received no
`turn/completed`, `item/started`, `item/completed`, or server request.
Both owners received their turn and item lifecycle notifications. This
window used ordinary message turns. Wait and prompt routing are covered
separately by the owner trial.

A second fixture run used `multi_agent_v1.spawn_agent` in the parent's
model response. With the child's model response held open, its ID
appeared alongside the parent when enumerating loaded IDs. The child's
`thread/read` returned the exact child ID, a non-null `sessionId` equal
to the parent's and a `parentThreadId` equal to the parent ID. The
child was active and the SQLite `thread_spawn_edges` row matched. Adding
the second shared owner and separate control to that run yielded three
active shared IDs and one active ID at the separate endpoint. The three
roots had distinct non-null sessions and null parent IDs.

## Failure and recorded fallback

The repository's actual `watch.Store.poll` returned two open `Message`
rows during the two shared turns. The control was absent. After the first
completion it returned one row. With the observer disconnected, a
fixture-only WebSocket endpoint accepted initialization and returned
JSON-RPC `-32601` for inventory. After the second owner completed, the
original SQLite reader returned zero open rows. This confirms the
recorded data source keeps moving through loss of coverage. No production
adapter or pane was exercised. Epoch filtering at dispatch is covered
by the replay trial.

Terminating the real server produced EOF on the observer; an immediate
fresh connection to the expired endpoint failed. The successful
reconnection earlier in the trial used a new socket connection to the
still-running server. Daemon replacement and recovery of a previously
active turn were outside the tested scope.

## Cost

Run 25 inventories per size at a two-second cadence. Alternate owner
connections when creating persistent idle threads. Page the loaded list
with limit 10 and verify full ID equality. Read every loaded thread during
each cycle in groups of at most four outstanding requests, comparing the
full thread ID, session, parent and idle status with the owner's
metadata. Reading each response used a one-second socket timeout. The
measurements use nearest-rank p95, including pages in inventory latency
and the complete refresh in cycle latency. Status gaps are per thread between
consecutive successful reads.

| Loaded threads | Inventories | Reads | Inventory p95 | Read p95 | Cycle p95 | Status gap p95 / max | Client CPU | Server CPU | CPU busy |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 25 | 25 | 5.59 ms | 5.30 ms | 10.90 ms | 2010.09 / 2018.88 ms | 0.02% | 0.24% | 5.15% |
| 10 | 25 | 250 | 2.06 ms | 1.68 ms | 9.17 ms | 2002.98 / 2022.14 ms | 0.04% | 0.30% | 4.85% |
| 50 | 25 | 1,250 | 3.65 ms | 1.04 ms | 19.45 ms | 2003.94 / 2013.28 ms | 0.18% | 0.84% | 4.57% |

All 1,525 reads matched the requested thread and owner metadata. Every
thread refreshed within the five-second budget during the timed run.

Client and server CPU use process user plus system time divided by
wall-clock time, as percentages of one logical CPU. CPU busy is aggregate
on CPUs 6–7 from `/proc/stat`, including trial activity and ambient
contention. Other trial workers used separate affinity. These are idle
thread measurements. There was no active model traffic or churn during
the timed samples.

## Reproduction

1. Create mode-0700 disposable homes and socket directories. Use the
   fixture provider in [the trial design](app-server-options.md), with
   loopback-only networking. Run each server with only `PATH`, `HOME`
   and `CODEX_HOME` in its environment. Start with
   `codex app-server --disable plugins --disable remote_plugin --listen unix://PATH`.
   For the timed run, inherit affinity from `taskset -c 6-7`.
2. Implement the socket handshake and frame handling above. Send
   `initialize` with client name and version, then `initialized`.
   From owner connections only, send `thread/start` with a synthetic working
   directory. Before starting turns, require the owner result's intended
   fixture provider and model. Team turns use `turn/start` with synthetic
   text input. The fixture accepts POST `/v1/responses` on 127.0.0.1,
   rejects Authorization, emits `response.created`, and waits on a test
   event. On release, emit `response.output_item.added`,
   `response.output_text.delta`, `response.output_item.done` and
   `response.completed` with a synthetic assistant text message.
3. For child membership, return a `function_call` item with namespace
   `multi_agent_v1`, name `spawn_agent`, and arguments containing a
   synthetic text item plus `fork_context: false`. Emit the arguments delta
   before the item and response completion. Hold the next model response
   and compare the loaded child metadata against its parent and SQLite.
4. Poll and compare the allowlisted observer reads, close and reconnect
   the observer, release each fixture event and check the SQLite rows. For the
   incompatible endpoint, complete the upgrade and reply to initialization
   with a result, then return `-32601` to `thread/loaded/list`. Repeat enumeration at 1, 10 and 50 loaded IDs. Close connections and
   terminate and reap app servers in a finally block before removing
   homes.

An initial exploratory child run triggered a default plugin checkout that
raced home cleanup. The remaining temporary directory was removed after
the subprocess exited. The direct socket scenarios were repeated
with the plugin switches above and a fresh network namespace with
loopback up and no external route. Only aggregate counts, method names,
error codes and timings are retained here.
