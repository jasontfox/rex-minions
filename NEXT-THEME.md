# Minions · Session focus and richer activity

**Baseline v0.5.0.** Keep the existing all-session view,
local watcher and vertical pane usable throughout. Each panel owns its
session selection. No changes to the live installation are part of
this plan.

| Order | Deliverable | Depends on | Release or gate |
| --- | --- | --- | --- |
| 1 | Quick session picker | v0.3.0 feed | Shipped in v0.4.0 |
| 2 | App-server research, isolated trials and design decision | 1 identity contract | Open design gate for 4 |
| 3 | Delegation task labels | 1 identity contract | Shipped in v0.5.0 |
| 4 | Implement verified activity detail | Completed design and successful evidence checks in 2 | Blocked, proposed v0.6.0 |

Future releases are proposed additive minor versions. At delivery use the next
available minor after the latest release, with patch releases for fixes.
Keep research decisions in the repository. Do not consume feature versions
for planning drafts.

## 1 · Pick a Codex session quickly

Completed in v0.4.0. The [design](docs/session-picker.md) and
[delivery plan](docs/session-picker-plan.md) describe the implemented picker.

**Goal.** Press **s**, move once or type a few characters, then press
**Enter**. Keep the default **All sessions**. This scopes the panel to
one Codex session across roots and descendants, independent of Rex tabs,
working directory and launch process.

```text
 Sessions                             Search  _
   All sessions                    5 open turns
 OPEN
 > 7a61   Atlas +2                   3 open   3s
   3bd9   Birch                      1 open  12s
   ?      Unassigned                 1 open   4m
 RECENT
   f091   Cedar                     finished  9m
   b3e2   Main                      finished 42m
 ↑↓ move    Enter select    Esc cancel
```

The example is fictional. The **a** shortcut applies in the main panel
only. In the picker type directly to search. Put the All row first,
highlight the current selection on open, and scroll to keep it visible.
Escape cancels without losing the old selection. Backspace edits the query.
A compact 24×6 picker keeps a scope line, search, two choices, position
and keys. Below 24×6, keep the existing resize hint.

- Show every open session, including quiet ones. Mark live active sessions
  distinctly once runtime evidence exists. Sort by newest observation
  within live, recorded open and recent groups. Break ties by full ID.
  Keep the highlighted ID stable as results update. Revalidate on Enter.
- Recent includes the 20 most recently finished, non-archived sessions
  from the past 24 hours. Exclude any already open. Use the last terminal
  turn time across descendants, verified against the installed history
  schema. Label interrupted and failed outcomes accurately. If an end time
  is unavailable, use last observed activity and label it Last seen.
- Index the last known safe root nickname or role, distinct short ID,
  activity age, count and outcome. Search full ID fragments or safe labels.
  Give common-prefix IDs distinct suffixes. Never use display aliases as
  keys. No prompt-derived titles, paths or command text. Indicate uncertain
  membership separately. Group unresolved rows under Unassigned without
  attaching them to a confirmed session on a guess.
- Save the scope kind and full session ID per block in self.state, scoped
  to the configured feed. Keep query, cursor and scroll in self.cache.
  Clear selection only on an explicit change or a different feed identity.
  Keep a selected finished session visible with its last outcome and age.
  If it ages out show “Session unavailable · a all” and keep the filter.
  A stale source preserves the selection and shows a warning. Never widen
  scope implicitly. Show filtered counts and identify the scope in the
  panel. Filtering is a view preference, not an access control.
- Extend watch.py with a bounded recent-session index. Use existing
  data_version invalidation, grouped latest-turn queries and cached root
  headers. Recheck time expiry even without writes. Avoid a rollout scan
  per keystroke. Keep the v1 open-row envelope, adding an optional sessions
  array and opaque stable feed identity. Budget the existing 1 MiB for
  open rows first. Drop recent entries before risking loss of open work.
  Old feeds support open-only selection with “Recent unavailable”.
  Update activity.lua, minions.lua and panel.lua, retaining the same flavor.

**Done when** two panes simultaneously show different selections from
one watcher. Test same names, colliding prefixes, nested active children
after parent completion, uncertain roots, no open turns, 21 recent sessions,
expiry, archive, stale recovery, rapid row changes, resize and plugin reload.
Verify v0.3.0 compatibility in both directions, no extra database reads on
picker keys, and no sensitive labels in captures. Publish the picker release.

## 2 · Decide how to observe detailed activity

**Gate open after isolated trials.** The [decision](docs/app-server-options.md#decision-after-the-01800-trials) records the missing stock-client execution evidence. Keep recorded activity until the gate passes.

[Research and proposed design](docs/app-server-options.md) compares four
paths, identifies what Codex 0.180.0 exposes, and specifies the trials.
Use a private, disposable home and two participating clients plus one
independent control. Preserve the exact session contract from increment 1.

**Done when** the design records transport, ownership, field-by-field
coverage, privacy policy, reconnect behavior, cost measurements and the
chosen fallback. Demonstrate a current operation for a participating agent,
correct waits and untouched prompt routing. If polling provides status only,
validate the owning-client event path before closing the design. If neither
path meets the detail goal, keep this gate open and document the missing
capability. A schema listing alone cannot pass the gate.

## 3 · Show delegation task labels

Completed in v0.5.0. The [design](docs/task-labels.md) and
[delivery plan](docs/task-labels-plan.md) describe how the watcher and
panel display task labels while preserving full IDs and v1 compatibility.

## 4 · Ship the verified activity design

After 2, implement only the proven transport and fallback. Build the
collector and event reducer alongside a replay-fixture tester. In parallel,
extend the Lua model and selected-row detail view against agreed synthetic
snapshots. Integrate through the one existing publisher. Keep runtime
integration optional and off until an endpoint or participating client is
configured. Document setup for new sessions, coverage limits, removal,
and restoration of the v0.4.0 watcher. Preserve the installed session picker.

**Done when** replay and isolated integration tests pass the matrix in
the research note and a real panel capture distinguishes current work,
waiting, last recorded activity and loss of coverage. Verify an old reader
still renders safe recorded rows. Publish the next minor, provisionally
**v0.6.0**, and smoke-test the downloaded archive.

## Execution and delivery controls

On a separate iteration request, follow the repository workflow in order.
For each increment use a feature branch from main, push the initial design,
resolve fresh-context EGM Goldfish reviews until clean, then do the same
for the implementation plan. Assign parallel workers and independent tests
with explicit file ownership. Use one PR per change, preserve branch
protections and verify merges and release tags. Keep the existing Python,
feed and native smoke suites green. Rehearse on isolated Rex servers.
Production setup, Codex client migration and configuration reloads require
a separately authorized rollout. No major new dependency without confirmation.
