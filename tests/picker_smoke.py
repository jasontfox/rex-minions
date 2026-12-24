"""Exercise the public session picker on a disposable Rex server."""

import argparse
from contextlib import ExitStack, closing
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import time

from block_smoke import Lab, REPO, until


A, B = "same-prefix-alpha", "same-prefix-beta"
TOKEN = "a" * 64
OLD = "local.minionslegacy.activity"
PRIVATE = "/PRIVATE_PATH DO_NOT_CAPTURE"
LEGACY_FILES = ("activity.lua", "panel.lua", "minions.lua", "watch.py")


def install_fixtures(lab):
    for name in LEGACY_FILES:
        old = subprocess.check_output(
            ["git", "show", f"v0.3.0:{name}"], cwd=REPO, text=True)
        old = old.replace('require("activity")', 'require("legacy_activity")')
        old = old.replace('require("panel")', 'require("legacy_panel")')
        (lab.root / f"legacy_{name}").write_text(old.replace("local.minions.activity", OLD))



def guard_key_reads(path):
    # The app's own reader is the only feed I/O entry point. Guard it for
    # the duration of every public key handler, excluding scheduled polls.
    guard = '''
local reading = activity.read
local handling_key = false
local violations = 0
activity.read = function(...)
    if handling_key then
        violations = violations + 1
    end
    return reading(...)
end

local function register(spec)
    for name, handler in pairs(spec.keys) do
        spec.keys[name] = function(...)
            handling_key = true
            local ok, result = pcall(handler, ...)
            handling_key = false
            if not ok then error(result) end
            return result
        end
    end
    spec.methods = spec.methods or {}
    spec.methods.key_reads = function() return {count = violations} end
    rex.block_type(spec)
end
'''
    plugin = path.read_text()
    probe = plugin.replace("rex.block_type {", guard + "\nregister {", 1)
    assert plugin != probe
    path.write_text(probe)


def publish(lab, now, entries, *, rows=(), token=TOKEN, path=None):
    path = path or lab.feed
    snapshot = {"version": 1, "sample": now, "health": "ok", "rows": rows, "count": len(rows)}
    if entries is not None:
        snapshot["sessions"] = [
            {"id": identifier, "name": name, "at": now - age, "outcome": outcome}
            for identifier, name, age, outcome in entries
        ]
    if token is not None:
        snapshot["feed"] = token
    scratch = path.with_suffix(".next")
    scratch.write_text(json.dumps(snapshot))
    scratch.chmod(0o600)
    scratch.replace(path)


def row(thread, session, now, certain=True, age=0):
    names = {"lake-row": "collect_inputs", "dune-row": "compare_outputs", "mist-row": "review_notes"}
    return dict(thread=thread, turn="turn", session=session, certain=certain,
                name=names[thread], at=now - age, item="Command")


def assert_no_elapsed(frame):
    assert not re.search(r"\b[0-9]+[smhd]\b", frame), frame


def assert_pair(frame, task, alias):
    lines = frame.splitlines()
    matches = [index for index, line in enumerate(lines) if line[4:].rstrip() == task]
    assert len(matches) == 1, frame
    index = matches[0]
    assert lines[index + 1:index + 2] == ["      " + alias], frame


def marked(frame):
    return next((line.strip() for line in frame.splitlines() if line.lstrip().startswith(">")), "")


def keys(lab, block, *sequence):
    lab.rx("send-key", *lab.target(block), *sequence)


def session_method(lab):
    path = lab.root / "method.json"
    block = lab.new(path=str(path))
    lab.resize(block, 80, 24)
    info = json.loads(lab.rx("block", "inspect", "-s", lab.session, block, "--json"))
    schema = info["api"]["methods"]["set_session"]["input_schema"]
    assert schema["required"] == ["session_id"] and schema["properties"]["session_id"]["type"] == "string"

    def select(identifier, matched):
        result = lab.rx("block", "call", *lab.target(block), "set_session",
                        json.dumps({"session_id": identifier}))
        assert json.loads(result) == {"session_id": identifier, "matched": matched}, result

    # An opening skill can select a session before the first sample arrives.
    select(A, False)
    now = int(time.time())
    publish(lab, now, [], path=path, rows=[row("lake-row", A, now), row("dune-row", B, now)])
    lab.frame(block, "Collect inputs", absent=("Compare outputs", "All sessions"))
    other = lab.new(path=str(path))
    lab.resize(other, 80, 24)
    lab.frame(other, "All sessions", "Collect inputs", "Compare outputs")
    keys(lab, block, "s")
    lab.frame(block, "Search")
    select(B, True)
    lab.frame(block, "Compare outputs", absent=("Search", "Collect inputs"))
    for args in ({}, {"session_id": 1}, {"session_id": ""}, {"session_id": "bad id"},
                 {"session_id": "x" * 129}):
        assert not lab.rx("block", "call", *lab.target(block), "set_session",
                          json.dumps(args), check=False)
    lab.frame(block, "Compare outputs", absent=("Collect inputs", "All sessions"))
    select("same-prefix", False)
    lab.frame(block, "Session unavailable", absent=("Collect inputs", "Compare outputs"))
    lab.frame(other, "All sessions", "Collect inputs", "Compare outputs")
    for target in (block, other):
        lab.rx("block", "close", "-s", lab.session, target)
    print("PASS: set_session discovery, cold start, exact filtering, validation and isolation")


def synthetic(lab):
    block = lab.new(path=str(lab.feed), motion=False)
    lab.resize(block, 80, 24)
    now = int(time.time())
    rows = [row("lake-row", A, now), row("dune-row", B, now, age=90),
            row("mist-row", A, now, certain=False, age=20)]
    sessions = [(A, "review_manifest", 0, "open"), (B, "review_manifest", 90, "open"),
                ("other-finished", "verify-release", 120, "completed"),
                ("other-interrupted", "Spruce", 180, "interrupted"),
                ("other-failed", "Fir", 240, "failed"),
                ("other-seen", "Alder", 300, "seen")]
    publish(lab, now, sessions, rows=rows)
    all_rows = lab.frame(block, "Collect inputs", "Compare outputs", "Review notes",
                         "2 recent", "1 quiet", absent=("lake", "dune", "mist"))
    keys(lab, block, "s")
    picker = lab.frame(block, "All sessions", "Search", "Unassigned", "Last seen",
                       "Completed", "Interrupted", "Failed")
    task_lines = [line for line in picker.splitlines() if "Review manifest" in line]
    assert len(task_lines) == 2 and all(line.rstrip().endswith("1 open") for line in task_lines), picker
    assert_no_elapsed(picker)
    aliases = [line.split()[0] for line in task_lines]
    assert len(set(aliases)) == 2 and all(len(alias) == 4 for alias in aliases), picker
    assert_pair(all_rows, "Collect inputs", "same")
    assert_pair(all_rows, "Compare outputs", "0000")
    assert_pair(all_rows, "Review notes", "same?")
    assert "All sessions" in marked(picker) and marked(picker).endswith("3 open"), picker
    for label, outcome in (("Verify release", "Completed"), ("Spruce", "Interrupted"),
                           ("Fir", "Failed"), ("Alder", "Last seen")):
        assert any(label in line and line.rstrip().endswith(outcome)
                   for line in picker.splitlines()), picker
    assert picker.index("All sessions") < picker.index("Review manifest") < picker.index("Verify release"), picker
    assert PRIVATE not in picker
    for separator in ("space", "shift+-"):
        keys(lab, block, "w", separator, "m", "a", "n")
        lab.frame(block, "Review manifest", "1/2", absent=("Verify release", "Unassigned"))
        keys(lab, block, "Escape", "s")
    for separator in ("space", "-"):
        keys(lab, block, "y", separator, "r", "e", "l")
        lab.frame(block, "Verify release", "1/1", absent=("Review manifest", "Unassigned"))
        keys(lab, block, "Escape", "s")
    keys(lab, block, "shift+b", "e", "t", "a", "Backspace", "a")
    lab.frame(block, "Review manifest", "1/1", absent=("Verify release", "Unassigned"))
    keys(lab, block, "Enter")
    selected = lab.frame(block, f"{aliases[1]} Review manifest", "Compare outputs",
                         "0 recent", "1 quiet", absent=("Collect inputs", "Review notes"))
    assert_pair(selected, "Compare outputs", aliases[1])
    keys(lab, block, "s")
    picker = lab.frame(block, "Search", "Unassigned")
    assert aliases[1] in marked(picker), picker
    keys(lab, block, "a", "Escape")
    lab.frame(block, "Compare outputs", absent=("Search", "Collect inputs", "Review notes"))

    # Move from All to Alpha, reorder the source under the cursor, then
    # remove Alpha. Enter must leave the picker open until another move.
    keys(lab, block, "a", "s", "Down")
    frame = lab.frame(block, "Search", "Review manifest")
    assert aliases[0] in marked(frame), frame
    now = int(time.time())
    publish(lab, now, [(A, "review_manifest", 60, "open"), (B, "review_manifest", 0, "open")],
            rows=[row("lake-row", A, now, age=60), row("dune-row", B, now)])
    frame = lab.frame(block, "Search", "3/3")
    assert aliases[0] in marked(frame), frame
    publish(lab, now, [(B, "review_manifest", 0, "open")], rows=[row("dune-row", B, now)])
    lab.frame(block, "Search", absent=("3/3",))
    keys(lab, block, "Enter")
    lab.frame(block, "Search")
    keys(lab, block, "Down", "Enter")
    lab.frame(block, absent=("Search",))

    # An uncertain row carrying Alpha's exact ID is still Unassigned.
    publish(lab, int(time.time()), sessions, rows=rows)
    keys(lab, block, "s")
    lab.frame(block, "Search", "Unassigned", "Verify release")
    keys(lab, block, "u", "n", "a", "Enter")
    unassigned = lab.frame(block, "? Unassigned", "Review notes", "1 recent", "0 quiet",
                           absent=("Collect inputs", "Compare outputs"))
    assert_pair(unassigned, "Review notes", "?")
    keys(lab, block, "a", "s", "a", "l", "p", "Enter")
    lab.frame(block, f"{aliases[0]} Review manifest", "Collect inputs", "1 recent",
              absent=("Review notes", "Compare outputs"))
    keys(lab, block, "s")
    lab.resize(block, 24, 6)
    compact = lab.frame(block, "Search")
    lines = compact.rstrip().splitlines()
    assert len(lines) == 6 and all(len(line) <= 24 for line in lines), compact
    assert "Search" in lines[1] and re.search(r"\d+/\d+", lines[4]), compact
    assert all(lines[index].strip() for index in (0, 2, 3, 5)), compact
    for width, height in ((23, 6), (24, 5)):
        lab.resize(block, width, height)
        lab.frame(block, "Resize")
    lab.resize(block, 24, 6)
    keys(lab, block, "Escape")
    selected = lab.frame(block, f"{aliases[0]} Review manifest", "1 recent", "0 quiet",
                         "Collect inputs", "s sessions",
                         absent=("Search", "Review notes", "Compare outputs"))
    lines = selected.rstrip().splitlines()
    assert len(lines) == 6 and all(len(line) <= 24 for line in lines), selected
    assert lines[2][4:].rstrip() == "Collect inputs", selected
    assert_pair(selected, "Collect inputs", aliases[0])
    lab.resize(block, 80, 24)

    # Empty scope must coexist with freshness warnings, including after
    # a failed read. Optional token omission preserves the selection.
    now = int(time.time())
    publish(lab, now, [], rows=[row("dune-row", B, now)])
    lab.frame(block, "Session unavailable · a all", absent=("Compare outputs", "All sessions"))
    lab.frame(block, "Session unavailable · a all", "Updates paused", absent=("Compare outputs",))
    publish(lab, int(time.time()), None, rows=[row("lake-row", A, int(time.time()))], token=None)
    recovered = lab.frame(block, "Collect inputs",
                          absent=("Updates paused", "All sessions", "Session unavailable · a all"))
    assert_pair(recovered, "Collect inputs", aliases[0])
    keys(lab, block, "s")
    lab.frame(block, "Recent unavailable", "Search")
    keys(lab, block, "Escape")
    now = int(time.time())
    publish(lab, now, [(A, PRIVATE, 0, "open")], rows=rows)
    keys(lab, block, "s")
    lab.frame(block, "Recent unavailable", "Collect inputs", "3 open",
              absent=("PRIVATE", "DO_NOT_CAPTURE"))
    keys(lab, block, "Escape")
    publish(lab, now, sessions, rows=rows, token="b" * 64)
    lab.frame(block, "All sessions", "Collect inputs", "Compare outputs", "Review notes")
    result = lab.rx("block", "call", *lab.target(block), "key_reads")
    assert json.loads(result) == {"count": 0}, result
    print("PASS: search, aliases, reorder/removal, unassigned, compact, stale, privacy and cached keys")
    return picker, compact


def sqlite_fixture(home):
    sessions = home / "sessions"
    sessions.mkdir(parents=True)
    now = int(time.time())
    with closing(sqlite3.connect(home / "state_5.sqlite")) as state, state:
        state.executescript("""
            CREATE TABLE threads (
                id TEXT PRIMARY KEY, rollout_path TEXT, agent_nickname TEXT,
                agent_role TEXT, source TEXT, archived INTEGER, agent_path TEXT
            );
            CREATE TABLE thread_spawn_edges (child_thread_id TEXT, parent_thread_id TEXT);
        """)
        roots = [("lake-root", A, "Atlas", 0), ("dune-root", B, "Atlas", 0),
                 ("gone-root", "archived-session", "Archived", 1)]
        roots += [(f"old-{i:02d}", f"recent-{i:02d}", f"Recent-{i:02d}", 0) for i in range(21)]
        for thread, session, nickname, archived in roots:
            rollout = sessions / f"{thread}.jsonl"
            rollout.write_text(json.dumps({"type": "session_meta", "payload": {
                "id": thread, "session_id": session, "title": PRIVATE}}) + "\n")
            task = "verify_bundle" if thread == "dune-root" else "publish_release"
            state.execute("INSERT INTO threads VALUES (?, ?, ?, ?, 'cli', ?, ?)",
                          (thread, str(rollout), nickname, PRIVATE, archived,
                           f"/root/private-scope/{task}"))
        state.executemany("INSERT INTO threads VALUES (?, NULL, ?, ?, 'cli', 0, ?)", [
            ("link-leaf", "LegacyLeaf", "Leaf", "/root/private-scope/sign_build"),
            ("fork-branch", None, None, None),
            ("mist-unknown", None, None, None),
        ])
        state.executemany("INSERT INTO thread_spawn_edges VALUES (?, ?)",
                          (("link-leaf", "fork-branch"), ("fork-branch", "lake-root")))
    history = sqlite3.connect(home / "thread_history_1.sqlite")
    with history:
        history.executescript("""
            CREATE TABLE thread_turns (
                thread_id TEXT, turn_id TEXT, status TEXT,
                started_at INTEGER, rollout_ordinal INTEGER, completed_at INTEGER
            );
            CREATE TABLE thread_items (
                thread_id TEXT, turn_id TEXT, item_type TEXT,
                completed_at_ms INTEGER, rollout_ordinal INTEGER
            );
        """)
        history.executemany("INSERT INTO thread_turns VALUES (?, 'turn', ?, ?, 1, ?)", [
            ("lake-root", "completed", now - 20, now - 18),
            ("fork-branch", "completed", now - 17, now - 15),
            ("link-leaf", "inProgress", now - 12, None),
            ("dune-root", "inProgress", now - 8, None),
            ("mist-unknown", "inProgress", now - 90, None),
            ("gone-root", "completed", now - 7, now - 5),
        ] + [(f"old-{i:02d}", "completed", now - 1000, now - 200 - i) for i in range(21)])
        history.execute("INSERT INTO thread_items VALUES ('link-leaf', 'turn', ?, ?, 2)",
                        (PRIVATE, (now - 10) * 1000))
    return history


def integration(lab):
    home = lab.root / "codex"
    history = lab.stack.enter_context(closing(sqlite_fixture(home)))
    command = ("--home", str(home), "--directory", str(lab.feed.parent))
    watcher = lab.start("watcher", [sys.executable, "-B", str(REPO / "watch.py"), *command])

    first = lab.new(path=str(lab.feed), motion=False)
    second = lab.new(path=str(lab.feed), motion=False)
    legacy = lab.new(OLD, path=str(lab.feed), motion=False)
    for block in (first, second, legacy):
        keys(lab, block, "Up")
    lab.frame(legacy, "link", "dune", "mist", "2 recent", "1 quiet",
              absent=("PRIVATE", "DO_NOT_CAPTURE"))
    for block in (first, second):
        lab.frame(block, "Sign build", "Verify bundle", "Agent", "mist?", "2 recent", "1 quiet",
                  absent=("link", "dune", "PRIVATE", "DO_NOT_CAPTURE"))
    lab.frame(legacy, "sign_b", absent=("LegacyLeaf",))
    for block, query, name in ((first, ("a", "l", "p"), "Publish release"),
                               (second, ("b", "e", "t"), "Verify bundle")):
        keys(lab, block, "s", *query)
        lab.frame(block, "1/1", name)
        keys(lab, block, "Enter")
    alpha = lab.frame(first, "same Publish release", "Sign build", "1 recent", "0 quiet",
                      absent=("Verify bundle", "Agent", "PRIVATE"))
    beta = lab.frame(second, "beta Verify bundle", "1 recent", "0 quiet",
                     absent=("Sign build", "Agent"))
    assert_pair(alpha, "Sign build", "same")
    assert_pair(beta, "Verify bundle", "beta")
    snapshot = json.loads(lab.feed.read_text())
    assert [item["id"] for item in snapshot["sessions"] if item["outcome"] != "open"] == [
        f"recent-{i:02d}" for i in range(20)], snapshot["sessions"]
    assert all(value not in lab.feed.read_text()
               for value in (PRIVATE, "Atlas", "LegacyLeaf", "private-scope"))

    now = int(time.time())
    with history:
        history.executemany("UPDATE thread_turns SET status = ?, completed_at = ? WHERE thread_id = ?",
                            (("failed", now, "link-leaf"), ("interrupted", now, "dune-root"),
                             ("completed", now, "mist-unknown")))
    for block, scope, outcome in ((first, "same Publish release", "Failed"),
                                  (second, "beta Verify bundle", "Interrupted")):
        frame = lab.frame(block, scope, outcome, "0 recent", "0 quiet",
                          absent=("Sign build", "Agent", "No history"))
        assert_no_elapsed(frame)
    lab.frame(legacy, "No open turns recorded")
    with (lab.root / "minions.lua").open("a") as plugin:
        plugin.write("\n-- Picker reload check\n")
    lab.rx("config", "reload")
    until("plugin restarted", lambda: len(re.findall(r"plugin is up.*plugin=minions\b",
                                                      (lab.root / "rex.log").read_text())),
          lambda count: count >= 2)
    lab.frame(first, "Publish release", "Failed", absent=("All sessions",))
    lab.frame(second, "Verify bundle", "Interrupted", absent=("All sessions",))

    # Generate a genuine old feed with an open session, then apply the
    # new reader's picker against it using a second, disposable output.
    old_output = lab.root / "old_feed"
    old_output.mkdir(mode=0o700)
    with history:
        history.execute("UPDATE thread_turns SET status = 'inProgress', started_at = ? "
                        "WHERE thread_id = 'link-leaf'", (int(time.time()),))
    subprocess.run([sys.executable, "-B", str(lab.root / "legacy_watch.py"), "--once",
                    "--home", str(home), "--directory", str(old_output)],
                   env=lab.env, check=True)
    old_feed = lab.new(path=str(old_output / "activity.json"), motion=False)
    keys(lab, old_feed, "Up")
    lab.frame(old_feed, "LegacyLeaf", "1 recent", absent=("link", "dune", "mist"))
    keys(lab, old_feed, "s", "Down")
    lab.frame(old_feed, "Recent unavailable", "LegacyLeaf")
    keys(lab, old_feed, "Enter")
    selected = lab.frame(old_feed, "same LegacyLeaf", "1 recent", absent=("All sessions", "link"))
    assert_pair(selected, "LegacyLeaf", "same")
    assert watcher.poll() is None
    print("PASS: shared SQLite watcher, nested ancestry, isolated scopes, reload and v0.3.0 interoperability")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="minions-picker-", dir="/tmp") as directory:
        root = Path(directory)
        try:
            with ExitStack() as stack:
                lab = Lab(root, stack)
                install_fixtures(lab)
                lab.server((("legacy_minions", OLD),), prepare=guard_key_reads)
                session_method(lab)
                wide, compact = synthetic(lab)
                if args.capture:
                    args.capture.write_text(wide.rstrip() + "\n\n" + compact.rstrip() + "\n")
                integration(lab)
        except Exception:
            for name in ("rex.log", "watcher.log"):
                log = root / name
                if log.exists():
                    for line in log.read_text().splitlines():
                        if name != "rex.log" or re.search(r"WARN|ERROR", line):
                            print(line, file=sys.stderr)
            raise


if __name__ == "__main__":
    main()
