# Minions · Start the watcher with the block

**Docker verification prepared for v0.7.2 · Delivery gated on CI**

Opening Minions should be enough. On a standard install in Docker, the
first panel starts the watcher in the background, other panels share it,
and closing the last panel stops it. No dedicated Rex session, visible
terminal, manual Python command, systemd service or Docker socket.
Keep the current Python SQLite reader as an internal helper. Removing
Python from the image is a separate decision.

## What worked

Use one **plugin-level** timer to own the child. Schedule it from the
block's create callback. Inside the timer start the watcher with
`rex.exec.start(argv, opts)` and keep the callback alive with
`handle:wait()`. Keep the handle and panel count in Lua module memory.
The last close requests termination through that handle. The waiting
callback handles exit and rechecks whether any panels still need it.

The distinction between callbacks matters. The
[Rex Lua reference](https://www.superlogical.com/rex/docs/reference/lua)
describes command lifetime, process handles and timers for scripts and
configuration. The following plugin behavior was measured on Rex
1.1.0-preview.3, API 65. Recheck it on new Rex versions.

| Launch method | Disposable server result |
| --- | --- |
| Start directly in `create` and return | The command received SIGTERM even with its handle saved. |
| Set `detach = true` | Block plugin rejected the option. |
| Wait for a long command inside `self:after` | A method call to the owning block timed out after two seconds. |
| Wait inside module-level `rex.after` | The panel remained responsive. A second block shared the same process and outlived the first. |

### Evidence from the real watcher

Ran inside the current Linux Docker container with tini as PID 1 and no
systemd. Used the v0.5.2 watcher unchanged, a private Rex socket and
state directory, a disposable plugin copy and synthetic SQLite fixtures.
No installed files, production sessions or real Codex records were
needed for the trial. This tested processes inside the running container,
not a fresh image build or a full Docker restart.

| Check | Observation |
| --- | --- |
| No panels, then two panels | No watcher initially. Both displayed the synthetic task in about 1.1 seconds, including the normal polling delay. |
| Two different Rex sessions on one server | One watcher. After closing the first panel, the other picked up a new database row from the same PID. |
| Picker and last close | Search opened and Escape returned. Closing the last panel stopped the child. Eight fast open/close cycles left none running. |
| Kill the watcher | The trial restarted it while a panel was open. |
| Reload config or restart plugin | Unchanged config retained the child. A module edit plus reload and an explicit plugin restart each replaced it. |
| Kill the disposable plugin | The prior child exited. Rex restored the block and a new watcher appeared. |
| Stop the disposable server | Its child exited. |
| Existing manual writer | The nonblocking lock protected the feed. Closing the block left the manual writer alive. In another run the plugin took over after that writer stopped. |

To reproduce, use the Lab and fixture helpers in
[tests/block_smoke.py](tests/block_smoke.py) with a temporary copy of
minions.lua. In the copy, count creates and closes across the module.
Schedule a 50 ms global timer on first open, recheck demand, start the
absolute Python executable with `-B`, the copied watch.py, explicit
`--directory` and synthetic `--home`, disable stdout and stderr capture
and wait in that timer. On final close call `handle:kill()`. Track child
processes by the unique temporary script path, confirm advancing sample
times and assert actual panel content. Repeat across sessions and force
failures only on disposable processes. The experiment used a short
200 ms retry delay to exercise recovery. Do not ship that policy.

## Alternatives

| Option | Tradeoff |
| --- | --- |
| **Rex plugin owns the helper** | Recommended. Uses the existing watcher, one process while needed, no extra infrastructure. Requires lifecycle tests on each supported Rex version. |
| Container entrypoint or supervisor | Useful if the feed must exist without panels. Requires image or startup changes, shutdown coordination and an always-running watcher. |
| Compose sidecar | Independent restarts, but needs matching user permissions and shared Codex databases, WAL files, rollout paths and output directory. More setup for one user. |
| Run `watch.py --once` on every tick | Simple process lifetime, but repeats Python startup, SQLite queries and header reads, losing the watcher's caches. |
| Read SQLite directly in the Lua panel | No built-in `rex.sqlite` surfaced in the probe. Replacing the reader would duplicate schema, privacy and caching logic or require a binding. |
| Hidden terminal or detached shell | A terminal still has a separate lifecycle. A background shell makes ownership and cleanup harder to verify. |

Docker's [process management guidance](https://docs.docker.com/engine/containers/multi-service_container/)
covers child reaping and the optional lightweight init. Keep the container's
existing Rex startup. Avoid adding systemd or another long-running service.

## Ordered increments

### 1 · Package a managed default

The v0.6.0 package makes the block path optional, preserves external
feeds and shows setup hints for missing prerequisites. Keep the manual
writer running until increment 2 adds process supervision. See the
[packaging design](docs/watcher-default.md).

**Depends on** the v0.5.2 feed and block contract. Install the helper with
the plugin using trusted absolute paths. Use one managed home and feed
per Rex server and account. Default to the existing private
`~/.rex-minions/activity.json` location, expanding the server user's home.
Allow server-side Python, Codex home and SQLite directory settings.
Make the block's path optional for new panels. Preserve existing custom
paths as external readers. Provide an explicit external mode for the
standard path too. Never turn a block-supplied path into an executable,
shell command or arbitrary output directory.

**Complete when** a fresh installation can open a default block without
an options script, existing explicit paths still work, and missing Python
or helper files give a short actionable warning. Verify no child during
configuration checks, plugin load or external-only use.

### 2 · Share and supervise the process

The v0.7.0 implementation starts one managed watcher on panel demand and
shares it across sessions on the same Rex server. The [supervision
design](docs/watcher-supervision.md) records the ownership, retry and
manual-writer behavior. The disposable Rex lifecycle suite exercises
launch, shutdown, recovery and coexistence.

**Depends on** 1. Keep one pending launch, one owned handle and an
idempotent set of registered blocks per managed feed. Never serialize a
handle or PID. Keep child work outside drawing, keyboard and per-block
poll callbacks. Start on first demand and signal only the owned child
on last close. Recheck demand on timer fire and after wait returns.
A close followed immediately by a reopen must leave one working writer.
Keep a hidden or temporarily disconnected block registered until close.

Retain the private directory, atomic publication and exclusive writer
lock in [watch.py](watch.py). Distinguish lock contention from launch
failure. When a manual writer owns the feed, consume its snapshots
without trying to launch every second or stopping it. Use an explicit
lock-busy result or equivalent reliable ownership signal. Retry with
bounded backoff when stale or after unexpected exit, for example 1, 2,
4, 8, 16 then 30 seconds, resetting after healthy operation. Do not
restart a running watcher just because its SQLite source is unavailable.
Surface startup, stale and failure states without private paths or logs.

**Complete when** automated tests cover the evidence table, simultaneous
opens, last-close races, an advancing external writer with no process
churn, missing dependencies, invalid directory permissions and recovery
after database loss. Verify no zombie, orphan or duplicate writer.

### 3 · Verify Docker and deliver

**Depends on** 2. Test an image with Rex and Python 3.10+ as a non-root
user, no systemd and a writable private data volume. Test cold start,
restored blocks after container restart, plugin reload, shutdown and
external mode. Include a setup with a read-only plugin directory and
a separate writable feed directory. Run the existing Python, feed,
native block and picker suites plus the new lifecycle tests.

**Complete when** a user opens Minions through the normal Rex block
launcher and sees data without running a script or managing a terminal.
Verify release installation from the downloaded archive, including
rollback to v0.5.2 and its manual watcher. Follow repository review,
branch, PR and release conventions during implementation.

The [Docker delivery plan](docs/watcher-docker-plan.md) adds pull request
and tag checks for the six local suites and an isolated container run.
The container run covers cold start, restart with restored panels and
rollback to the manual watcher in v0.5.2. The v0.7.1 tag run verified
both downloaded archives and passed Docker cold start, restored panels
after restart, and rollback. The lifecycle suite failed when a
lock-contention probe was still exiting after the manual writer stopped,
so v0.7.1 remains unpublished. The v0.7.2 candidate waits for those probes
to exit before checking takeover. Publish v0.7.2 after both checks pass on
the pull request and the tagged merge, including the downloaded candidate
archive on the tag run.

**Migration is separate from research.** Leave the existing watcher
running until a managed installation has recognized its feed. During an
authorized rollout stop only that known manual writer, verify automatic
takeover and an advancing heartbeat, then retire its old terminal.
