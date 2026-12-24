"""Exercise the native Minions block on a disposable Rex server."""

import json
import os
from pathlib import Path
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack, closing

REPO = Path(__file__).resolve().parents[1]
FLAVOR = "local.minions.activity"
LAYOUT = "local.minionstest.layout"
CUT = "local.minionscut.activity"
CSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
PULSES = ("▂▅█▃", "▅█▃▂", "█▃▂▅", "▃▂▅█")


def until(label, probe, accept, seconds=8):
    deadline = time.monotonic() + seconds
    while True:
        last = probe()
        if accept(last):
            return last
        if time.monotonic() >= deadline:
            raise AssertionError(f"{label}: last result {last!r}")
        time.sleep(0.08)


def stop(process):
    if process.poll() is None:
        process.send_signal(signal.SIGCONT)
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


class Lab:
    def __init__(self, root, stack):
        self.root = root
        self.stack = stack
        home = root / "home"
        home.mkdir()
        self.env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        self.endpoint = f"unix://{root / 'socket'}"
        self.feed = root / "feed" / "activity.json"
        self.feed.parent.mkdir(mode=0o700)

    def start(self, name, command):
        with (self.root / f"{name}.log").open("w") as log:
            process = subprocess.Popen(command, env=self.env, stdout=log, stderr=log)
        self.stack.callback(stop, process)
        return process

    def rx(self, *args, check=True):
        command = ["rex", "-S", self.endpoint, "--autostart=false", "--timeout=2s", *args]
        result = subprocess.run(command, env=self.env, text=True, capture_output=True, timeout=4)
        if check and result.returncode:
            raise AssertionError(f"{args}: {result.stderr.strip() or result.stdout.strip()}")
        return result.stdout if result.returncode == 0 else ""

    def server(self, plugins=(), prepare=None):
        for name in ("activity.lua", "minions.lua", "panel.lua", "tests/block_layout.lua"):
            shutil.copy(REPO / name, self.root)
        # Exercise the real draw adapter on Rex frame regions. This private
        # copy is the only block that accepts synthetic frame dimensions.
        plugin = (self.root / "minions.lua").read_text()
        plugin = plugin.replace(FLAVOR, CUT, 1).replace(
            'ascii = "boolean?"', 'ascii = "boolean?", width = "number", height = "number"', 1)
        draw = "draw = function(self, frame)"
        assert plugin.count(draw) == 1, "could not find native draw adapter"
        plugin = plugin.replace(draw, draw + """
        frame = frame:cut_left(self.options.width)
        frame = frame:cut_top(self.options.height)""", 1)
        (self.root / "block_cut.lua").write_text(plugin)
        if prepare:
            prepare(self.root / "minions.lua")
        config = self.root / "init.lua"
        config.write_text((REPO / "example/init.lua").read_text() +
                          '\nrex.plugin { name = "block_layout", module = "block_layout" }\n'
                          'rex.plugin { name = "block_cut", module = "block_cut" }\n' +
                          ''.join(f'rex.plugin {{ name = "{module}", module = "{module}" }}\n'
                                  for module, _ in plugins))
        self.rx("config", "check", str(config))
        self.start("rex", ["rex", "server", "run", "--listen", self.endpoint, "--restore=false",
                           "--state-dir", str(self.root / "state"), "--config", str(config)])
        until("block types available", lambda: self.rx("block", "types", check=False),
              lambda types: all(re.search(re.escape(kind) + r".*available", types)
                                for kind in (FLAVOR, LAYOUT, CUT, *(kind for _, kind in plugins))))
        self.session = self.rx("new", "block-test", "--shell=none", "--", "/bin/sleep", "120").strip()
        self.anchor = self.rx("block", "list", "-s", self.session).splitlines()[1].split()[1]
        layout = self.new(LAYOUT)
        result = self.rx("block", "call", *self.target(layout), "check")
        assert json.loads(result) == {"ok": True}, result
        self.rx("block", "close", "-s", self.session, layout)
        print("PASS: deterministic Lua layout at 80×24, 60×16, 32×16, 24×6 and below minimum", flush=True)

    def target(self, block):
        return ("-s", self.session, "-b", block)

    def new(self, flavor=FLAVOR, **options):
        return self.rx("block", "new", *self.target(self.anchor), flavor, json.dumps(options)).strip()

    def capture(self, block, mode="text"):
        return self.rx("capture", *self.target(block), "--format", mode, "--trim")

    def frame(self, block, *required, absent=(), seconds=8):
        return until(f"frame with {required} and without {absent}", lambda: self.capture(block),
                     lambda frame: all(word in frame for word in required)
                     and not any(word in frame for word in absent), seconds)

    def key(self, block, key):
        self.rx("send-key", *self.target(block), key)

    def resize(self, block, width, height):
        args = {"block_id": block, "args": {"columns": width, "rows": height}}
        self.rx("api", "call", "-s", self.session, "local.minions.resize", json.dumps(args))
        args["args"] = {}
        result = json.loads(self.rx("api", "call", "-s", self.session, "local.minions.size",
                                    json.dumps(args)))
        assert (result["columns"], result["rows"]) == (width, height), result



def fixture(root):
    sessions = root / "sessions"
    sessions.mkdir(parents=True)
    with closing(sqlite3.connect(root / "state_5.sqlite")) as db, db:
        db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE threads (
                id TEXT PRIMARY KEY, rollout_path TEXT, agent_nickname TEXT,
                agent_role TEXT, source TEXT, agent_path TEXT
            );
            CREATE TABLE thread_spawn_edges (child_thread_id TEXT, parent_thread_id TEXT);
        """)
        for thread, session, task in (("a111", "s111", "build_ios-signed"),
                                      ("b223", "s222", "review_manifest"),
                                      ("c333", "s111", "verify-release")):
            rollout = sessions / f"{thread}.jsonl"
            rollout.write_text(json.dumps({"type": "session_meta", "payload": {
                "id": thread, "session_id": session}}) + "\n")
            db.execute("INSERT INTO threads VALUES (?, ?, 'Legacy', NULL, 'cli', ?)",
                       (thread, str(rollout), "/root/" + task))
        db.execute("INSERT INTO thread_spawn_edges VALUES ('c333', 'a111')")
    history = sqlite3.connect(root / "thread_history_1.sqlite")
    history.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE thread_turns (
            thread_id TEXT, turn_id TEXT, status TEXT,
            started_at INTEGER, rollout_ordinal INTEGER
        );
        CREATE TABLE thread_items (
            thread_id TEXT, turn_id TEXT, item_type TEXT,
            completed_at_ms INTEGER, rollout_ordinal INTEGER
        );
    """)
    return history


def inspect_vt(lab, block, plain, glyph, rgb):
    vt = lab.capture(block, "vt")
    assert re.search(r"\x1b\[[0-9;]*38;2;" + rgb + r"(?:;|m)", vt), repr(vt)
    assert glyph in vt and glyph in plain, repr(vt)
    unstyled = CSI.sub("", vt)
    assert glyph in unstyled, repr(vt)
    return unstyled


def run(lab):
    lab.server()
    relative = lab.new(path="activity.json")
    lab.key(relative, "m")
    lab.frame(relative, "History unavailable", absent=("activity.json", "No open turns"))
    lab.rx("block", "close", "-s", lab.session, relative)

    block = lab.new(path=str(lab.feed))
    lab.key(block, "m")
    lab.frame(block, "History unavailable", absent=("No open turns",))

    home = lab.root / "codex"
    history = lab.stack.enter_context(closing(fixture(home)))
    watcher = lab.start("watcher", [sys.executable, "-B", str(REPO / "watch.py"),
                                    "--home", str(home), "--directory", str(lab.feed.parent)])
    lab.frame(block, "No open turns recorded", seconds=2.25)
    now = int(time.time())
    with history:
        history.executemany("INSERT INTO thread_turns VALUES (?, 'turn', 'inProgress', ?, 1)",
                            (("a111", now), ("b223", now), ("c333", now - 75)))
    lab.frame(block, "2 recent", "1 quiet", "s111", "s222", "m motion off", "◆", seconds=2.25)

    with history:
        history.execute("INSERT INTO thread_items VALUES ('a111', 'turn', 'commandExecution', ?, 2)",
                        (int(time.time()) * 1000,))
    lab.frame(block, "Command", seconds=2.25)

    lab.key(block, "m")
    lab.frame(block, "m motion on", "a111", "b223", "c333", "Command")
    info = json.loads(lab.rx("block", "inspect", "-s", lab.session, block, "--json"))
    assert info["block"]["flavor"] == FLAVOR, info["block"]
    # Preview.3 throttles unseen blocks. Refresh the native frame with an
    # Up key at the top while the watcher is stopped, so phase changes cannot
    # depend on database activity. The layout test checks all four frames.
    watcher.send_signal(signal.SIGSTOP)
    seen = set()

    def moving(frame):
        rows = {alias: next(line for line in frame.splitlines() if alias in line)
                for alias in ("a111", "b223", "c333")}
        assert rows["c333"].lstrip().startswith("····"), rows
        first, second = (rows[alias].split()[0] for alias in ("a111", "b223"))
        assert first in PULSES and second in PULSES and first != second, rows
        seen.add((first, second))
        return len(seen) >= 3

    def redraw():
        lab.key(block, "Up")
        return lab.capture(block)

    until("independent moving pulses", redraw, moving, 3)
    watcher.send_signal(signal.SIGCONT)
    captures = []

    lab.key(block, "Up")
    lab.frame(block, "a111", "1/3", "2 recent", "1 quiet")

    def comparable(screen):
        # Ages may tick between separate plain and VT captures.
        return [re.sub(r"\b\d+[smhd]\b", "<age>", line.rstrip())
                for line in CSI.sub("", screen).rstrip().splitlines()]

    lab.key(block, "m")
    lab.frame(block, "m motion off")
    for width, height in ((80, 24), (60, 16), (32, 16), (24, 6), (23, 6), (24, 5)):
        lab.resize(block, width, height)
        cut = lab.new(CUT, path=str(lab.feed), width=width, height=height, motion=False)
        lab.key(cut, "Up")
        expected = ("Resize to",) if width < 24 or height < 6 else ("m motion off", "2 recent")
        screen = lab.frame(block, *expected)
        lines = screen.rstrip().splitlines()
        assert len(lines) <= height and all(len(line) <= width for line in lines), screen
        matches = comparable(screen)
        for capture in (lab.capture(block, "vt"), lab.frame(cut, *expected), lab.capture(cut, "vt")):
            assert comparable(capture) == matches, (screen, capture)
        if width >= 60:
            assert "TASK" in lines[2] and "Build ios signed" in screen, screen
            assert "Review manifest" in screen and "Verify release" in screen, screen
        if width == 32:
            assert "Build ios signe" in screen and "Build ios signed" not in screen, screen
        if width == 24 and height == 6:
            assert len(lines) == 6 and "Build ios…" in lines[2], screen
            assert re.search(r"\d+s$", lines[2]), screen
            assert "a111 s111 · Command" in lines[3], screen
        if (width, height) in ((80, 24), (24, 6)):
            captures.append(f"## {width}×{height}\n\n```text\n{screen.rstrip()}\n```\n")
        lab.rx("block", "close", "-s", lab.session, cut)
    print("PASS: exact native sizes and matching plain/VT frame cuts", flush=True)

    lab.resize(block, 24, 6)
    lab.key(block, "m")
    lab.frame(block, "a111", "1/3", "m motion on")
    lab.key(block, "Down")
    lab.frame(block, "b223", "2/3")
    lab.key(block, "Down")
    lab.frame(block, "c333", "3/3", "····")
    lab.key(block, "Up")
    lab.frame(block, "b223", "2/3")

    # Seed the build task near the quiet threshold, then let it cross without a write.
    with history:
        history.execute("INSERT INTO thread_items VALUES ('a111', 'turn', 'agentMessage', ?, 3)",
                        ((int(time.time()) - 56) * 1000,))
    lab.frame(block, "b223", "2/3", "2 recent", "1 quiet", seconds=2.25)
    lab.frame(block, "b223", "1/3", "1 recent", "2 quiet", seconds=6.5)
    with history:
        history.execute("INSERT INTO thread_items VALUES ('a111', 'turn', 'fileChange', ?, 4)",
                        (int(time.time()) * 1000,))
    lab.frame(block, "a111", "1/3", "2 recent", "File change", seconds=2.25)
    lab.resize(block, 80, 24)

    watcher.send_signal(signal.SIGSTOP)
    sample = json.loads(lab.feed.read_text())["sample"]
    stale = lab.frame(block, "Updates paused", "a111", "b223", "c333",
                      absent=("2 recent", "◆", *PULSES), seconds=max(1, sample + 7.3 - time.time()))
    inspect_vt(lab, block, stale, "Updates paused", "255;212;135")
    watcher.send_signal(signal.SIGCONT)
    lab.frame(block, "2 recent", "File change", absent=("Updates paused",), seconds=2.25)

    watcher.send_signal(signal.SIGSTOP)
    broken = lab.feed.with_suffix(".invalid")
    broken.write_text("{")
    broken.replace(lab.feed)
    lab.frame(block, "History unavailable", "a111", absent=PULSES, seconds=1.4)
    watcher.send_signal(signal.SIGCONT)
    lab.frame(block, "2 recent", absent=("History unavailable",), seconds=2.25)

    lab.key(block, "m")
    frozen = lab.frame(block, "m motion off", "◆", "····", absent=PULSES)
    unstyled = inspect_vt(lab, block, frozen, "◆", "105;225;199")
    for alias in ("a111", "b223", "c333", "s111", "s222"):
        assert alias in unstyled and alias in frozen, (alias, unstyled)
    config = lab.root / "minions.lua"
    with config.open("a") as lua:
        lua.write("\n-- Reload smoke test\n")
    lab.rx("config", "reload")
    lab.frame(block, "m motion off", "◆", absent=PULSES)
    until("plugin restarted on reload",
          lambda: len(re.findall(r"(?m)^.*plugin is up.*plugin=minions\b",
                                 (lab.root / "rex.log").read_text())),
          lambda starts: starts >= 2)

    ascii_block = lab.new(path=str(lab.feed), motion=False, ascii=True)
    lab.key(ascii_block, "Up")
    ascii_frame = lab.frame(ascii_block, "m motion off", "+", "....")
    assert ascii_frame.isascii(), ascii_frame
    lab.rx("block", "close", "-s", lab.session, ascii_block)

    lab.key(block, "m")
    lab.frame(block, "m motion on", "2 recent")
    with history:
        history.executemany("INSERT INTO thread_turns VALUES (?, 'turn', 'completed', ?, 5)",
                            ((alias, now) for alias in ("a111", "b223")))
    lab.frame(block, "0 recent", "1 quiet", "c333", absent=("a111", "b223", "◆", *PULSES),
              seconds=2.25)
    with history:
        history.execute("INSERT INTO thread_turns VALUES ('c333', 'turn', 'completed', ?, 5)",
                        (now,))
    lab.frame(block, "No open turns recorded", absent=("c333", "◆", *PULSES), seconds=2.25)
    # Orphan history is supported and gives us enough rows to overflow the
    # real default viewport without fabricating client resize support.
    with history:
        history.executemany("INSERT INTO thread_turns VALUES (?, 'scroll', 'inProgress', ?, 1)",
                            ((f"x{i:03d}", now - 75) for i in range(26)))
    lab.frame(block, "1/26", "26 quiet", "x000", absent=("x025",), seconds=2.25)
    lab.key(block, "Down")
    lab.frame(block, "2/26", "26 quiet", "x001", absent=("x000",))
    for _ in range(8):
        lab.key(block, "Down")
    lab.frame(block, "x025", "26 quiet")
    lab.key(block, "Up")
    lab.frame(block, "26 quiet", absent=("x025",))
    lab.rx("block", "close", "-s", lab.session, block)
    listing = lab.rx("block", "list", "-s", lab.session)
    assert block not in listing and lab.anchor in listing, listing
    print("PASS: native frames, keys, synthetic SQLite watcher, degradation, reload and close")
    return "# Minions task labels\n\n" + "\n".join(captures)


def main():
    with tempfile.TemporaryDirectory(prefix="minions-block-", dir="/tmp") as directory:
        root = Path(directory)
        try:
            with ExitStack() as stack:
                review = run(Lab(root, stack))
        except Exception:
            for name in ("rex.log", "watcher.log"):
                log = root / name
                if log.exists():
                    for line in log.read_text().splitlines():
                        if name != "rex.log" or re.search(r"WARN|ERROR", line):
                            print(line, file=sys.stderr)
            raise
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_text(review)


if __name__ == "__main__":
    main()
