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
from html import unescape

REPO = Path(__file__).resolve().parents[1]
FLAVOR = "local.minions.activity"
LAYOUT = "local.minionstest.layout"
CUT = "local.minionscut.activity"
CSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
PULSES = "▂▅█"
AGES = re.compile(r"\b\d+[smhd]\b")
MINT = "105;225;199"
AMBER = "255;212;135"
MUTED = "147;167;191"
SUBTITLE = "136;157;185"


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


def row_line(frame, task):
    return next(line for line in frame.splitlines() if task in line)


def vt_style(vt_line, text):
    prefix, match, _ = vt_line.partition(text)
    assert match, vt_line
    color, bold = None, False
    for sgr in re.findall(r"\x1b\[([0-9;]*)m", prefix):
        codes = re.findall(r"38;2;(\d+;\d+;\d+)|(\d+)", sgr or "0")
        for truecolor, code in codes:
            if truecolor:
                color = truecolor
            elif code in ("0", "39"):
                color = None
            if code in ("0", "22"):
                bold = False
            elif code == "1":
                bold = True
    return color, bold


def assert_vt_color(vt_line, text, rgb):
    assert vt_style(vt_line, text)[0] == rgb, repr(vt_line)


def assert_pair(frame, task, alias):
    lines = frame.splitlines()
    index = lines.index(row_line(frame, task))
    assert lines[index].index(task) == 4 and lines[index].rstrip().endswith(task), frame
    assert lines[index + 1].rstrip() == "      " + alias, frame
    return index


def assert_private(frame, *identifiers):
    for text in (*identifiers, "THREAD", "LAST RECORD", "Recorded", "CODEX", "TASK", "SESSION"):
        assert text not in frame, frame
    assert not AGES.search(frame), frame


def check_native_icons(lab):
    items = (
        ("Command", "❯", ">", "Compile", 0, MINT),
        ("Tool", "⚙", "*", "Inspect", 3, MINT),
        ("File change", "✎", "/", "Patch", 22, AMBER),
        ("Message", "✉", "@", "Explain", 24, AMBER),
        ("Turn start", "▶", "+", "Prepare", 75, MUTED),
        ("Other", "◇", "?", "Explore", 85, MUTED),
    )
    now = int(time.time())
    feed = lab.feed.with_name("icons.json")
    rows = [
        dict(thread=f"t{i:03d}-private", turn="internal-turn", session="s999",
             certain=i != 5, name=task.lower(), item=item, at=now - age)
        for i, (item, _, _, task, age, _) in enumerate(items)
    ]
    feed.write_text(json.dumps(dict(version=1, health="ok", sample=now, rows=rows, count=len(rows))))
    captures = []
    html = None
    for ascii_mode in (False, True):
        block = lab.new(path=str(feed), motion=False, ascii=ascii_mode)
        lab.resize(block, 80, 24)
        frame = lab.frame(block, "4 recent", "2 quiet", "Explore", "m motion off")
        vt = lab.capture(block, "vt")
        assert frame.splitlines()[0].startswith("All sessions"), frame
        assert frame.splitlines()[0].endswith("2 quiet"), frame
        if ascii_mode:
            assert frame.isascii(), frame
        for i, (item, icon, fallback, task, _, rgb) in enumerate(items):
            line = row_line(frame, task)
            glyph = fallback if ascii_mode else icon
            suffix = "s999?" if i == 5 else "s999"
            assert line.startswith(glyph + "   ") and line.index(task) == 4, frame
            index = assert_pair(frame, task, suffix)
            assert item not in line, line
            vt_line = row_line(vt, task)
            assert CSI.sub("", vt_line).rstrip() == line.rstrip(), repr(vt_line)
            assert_vt_color(vt_line, glyph, rgb)
            assert vt_style(vt_line, task)[1], repr(vt_line)
            vt_alias = vt.splitlines()[index + 1]
            assert vt_style(vt_alias, suffix) == (SUBTITLE, False), repr(vt_alias)
        assert_private(frame, *(row["thread"][:4] for row in rows))
        assert frame.index("Explain") < frame.index("Quiet / still open") < frame.index("Prepare"), frame
        if not ascii_mode:
            html = lab.capture(block, "html")
            assert all(glyph in unescape(html) for _, glyph, _, _, _, _ in items), html
            captures.append(f"## 80×24\n\n```text\n{frame.rstrip()}\n```\n")
        lab.rx("block", "close", "-s", lab.session, block)
    print("PASS: all six native glyphs and ASCII variants preserve task and subtitle styles and alignment", flush=True)
    return captures, html


def run(lab):
    lab.server()
    config = lab.root / "minions.lua"
    version = re.search(r'^local VERSION = "([^"]+)"', config.read_text(), re.M)[1]
    if os.environ.get("GITHUB_REF_TYPE") == "tag":
        assert version == os.environ["GITHUB_REF_NAME"], "Minions version must match the release tag"
    captures, html = check_native_icons(lab)
    relative = lab.new(path="activity.json")
    lab.key(relative, "m")
    lab.frame(relative, "History unavailable", absent=("activity.json", "No open turns"))
    lab.key(relative, "v")
    lab.frame(relative, "History unavailable", f"Minions {version}")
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
    lab.frame(block, "2 recent", "1 quiet", "s111", "s222", "m motion off", "▶", seconds=2.25)

    with history:
        history.execute("INSERT INTO thread_items VALUES ('a111', 'turn', 'commandExecution', ?, 2)",
                        (int(time.time()) * 1000,))
    lab.frame(block, "❯", "Build ios signed", seconds=2.25)

    lab.key(block, "m")
    lab.frame(block, "m motion on", "❯", "Review manifest", "Verify release")
    info = json.loads(lab.rx("block", "inspect", "-s", lab.session, block, "--json"))
    assert info["block"]["flavor"] == FLAVOR, info["block"]
    # Preview.3 throttles unseen blocks. An Up key refreshes the native
    # frame so changes can be captured even when the watcher is stopped.
    watcher.send_signal(signal.SIGSTOP)
    seen = set()

    def moving(frame):
        first = row_line(frame, "Build ios signed")
        second = row_line(frame, "Review manifest")
        quiet = row_line(frame, "Verify release")
        assert first[0] == "❯" and second[0] == quiet[0] == "▶", frame
        assert quiet[2] == " " and first[2] in PULSES and second[2] in PULSES, frame
        seen.add(first[2])
        return len(seen) == 3

    def redraw():
        lab.key(block, "Up")
        return lab.capture(block)

    until("native pulse states", redraw, moving, 3)
    watcher.send_signal(signal.SIGCONT)

    def comparable(screen):
        return [line.rstrip() for line in CSI.sub("", screen).rstrip().splitlines()]

    lab.key(block, "m")
    lab.frame(block, "m motion off")
    for width, height in ((80, 24), (60, 17), (60, 16), (32, 16), (24, 6), (23, 6), (24, 5)):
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
        assert_private(screen, "a111", "b223", "c333", "Command", "Turn start")
        if width >= 32 and height >= 6:
            assert lines[0].startswith("All sessions") and lines[0].endswith("1 quiet"), screen
            for task, alias in (("Build ios signed", "s111"), ("Review manifest", "s222"),
                                ("Verify release", "s111")):
                assert_pair(screen, task, alias)
                assert row_line(screen, task)[2] == " ", screen
        if width == 24 and height == 6:
            assert len(lines) == 6 and lines[0] == "All sessions", screen
            assert "2 recent" in lines[1] and "1 quiet" in lines[1], screen
            assert assert_pair(screen, "Build ios signed", "s111") == 2
            assert "Review" not in screen and "Verify" not in screen, screen
            captures.append(f"## 24×6\n\n```text\n{screen.rstrip()}\n```\n")
        lab.rx("block", "close", "-s", lab.session, cut)
    print("PASS: exact native sizes and matching plain/VT frame cuts", flush=True)

    lab.resize(block, 24, 6)
    lab.key(block, "m")
    lab.frame(block, "Build ios signed", "1/3", "m motion on")
    lab.key(block, "Down")
    frame = lab.frame(block, "Review manifest", "2/3", absent=("Build ios", "Verify release"))
    assert_pair(frame, "Review manifest", "s222")
    lab.key(block, "v")
    lab.frame(block, "Review manifest", f"Minions {version}", "2/3")
    lab.frame(block, "Review manifest", "m motion on", "2/3", absent=(f"Minions {version}",))
    lab.key(block, "Down")
    frame = lab.frame(block, "Verify release", "3/3", absent=("Build ios", "Review manifest"))
    assert_pair(frame, "Verify release", "s111")
    lab.key(block, "Down")
    lab.frame(block, "Verify release", "3/3")
    lab.key(block, "Up")

    # Seed the build task near the quiet threshold, then let it cross without a write.
    with history:
        history.execute("INSERT INTO thread_items VALUES ('a111', 'turn', 'agentMessage', ?, 3)",
                        ((int(time.time()) - 56) * 1000,))
    lab.frame(block, "Review manifest", "2/3", "2 recent", "1 quiet", seconds=2.25)
    lab.frame(block, "Review manifest", "1/3", "1 recent", "2 quiet", seconds=6.5)
    lab.key(block, "Down")
    lab.frame(block, "Build ios signed", "2/3", seconds=2.25)
    with history:
        history.execute("INSERT INTO thread_items VALUES ('a111', 'turn', 'fileChange', ?, 4)",
                        (int(time.time()) * 1000,))
    lab.frame(block, "Build ios signed", "1/3", "2 recent", "✎", seconds=2.25)
    lab.key(block, "Down")
    lab.frame(block, "Review manifest", "2/3")
    lab.resize(block, 80, 24)

    lab.frame(block, "1/3", "Build ios signed", "Review manifest", "Verify release")
    watcher.send_signal(signal.SIGSTOP)
    sample = json.loads(lab.feed.read_text())["sample"]
    stale = until("stale frame with rows and no pulse", redraw,
                  lambda frame: all(word in frame for word in
                                    ("Updates paused", "last read", "Build ios signed",
                                     "Review manifest", "Verify release"))
                  and all(word not in frame for word in ("2 recent", *PULSES)),
                  seconds=max(1, sample + 8 - time.time()))
    assert re.search(r"last read \d+s ago", stale), stale
    stale_vt = lab.capture(block, "vt")
    assert_vt_color(row_line(stale_vt, "Updates paused"), "Updates paused", AMBER)
    assert vt_style(row_line(stale_vt, "Build ios signed"), "Build ios signed") == (MUTED, False)
    assert_vt_color(row_line(stale_vt, "Build ios signed"), "✎", MUTED)
    watcher.send_signal(signal.SIGCONT)
    recovered = lab.frame(block, "2 recent", "✎", absent=("Updates paused",), seconds=2.25)
    assert row_line(recovered, "Build ios signed")[2] in PULSES, recovered

    watcher.send_signal(signal.SIGSTOP)
    broken = lab.feed.with_suffix(".invalid")
    broken.write_text("{")
    broken.replace(lab.feed)
    lab.frame(block, "History unavailable", "Build ios signed", absent=PULSES, seconds=2.25)
    watcher.send_signal(signal.SIGCONT)
    recovered = lab.frame(block, "2 recent", absent=("History unavailable",), seconds=2.25)
    assert row_line(recovered, "Build ios signed")[2] in PULSES, recovered

    lab.key(block, "m")
    frozen = lab.frame(block, "m motion off", "✎", absent=PULSES)
    assert_private(frozen, "a111", "b223", "c333", "File change", "Turn start")
    assert "s111" in frozen and "s222" in frozen, frozen
    config.write_text(config.read_text().replace(f'local VERSION = "{version}"',
                                                 'local VERSION = "v9.9.9-test"'))
    lab.key(block, "v")
    lab.frame(block, f"Minions {version}", absent=("v9.9.9-test",))
    lab.rx("config", "reload")
    lab.frame(block, "m motion off", "✎", absent=PULSES)
    until("plugin restarted on reload",
          lambda: len(re.findall(r"(?m)^.*plugin is up.*plugin=minions\b",
                                 (lab.root / "rex.log").read_text())),
          lambda starts: starts >= 2)

    lab.key(block, "v")
    lab.frame(block, "Minions v9.9.9-test")
    lab.key(block, "s")
    lab.key(block, "v")
    lab.frame(block, "Search: v", absent=("Minions v9.9.9-test",))
    lab.key(block, "Escape")
    lab.key(block, "m")
    lab.frame(block, "m motion on", "2 recent")
    lab.resize(block, 24, 6)
    lab.key(block, "Down")
    lab.frame(block, "Review manifest", "2/3")
    with history:
        history.executemany("INSERT INTO thread_turns VALUES (?, 'turn', 'completed', ?, 5)",
                            ((alias, now) for alias in ("a111", "b223")))
    lab.frame(block, "0 recent", "1 quiet", "Verify release", "1/1",
              absent=("Build ios signed", "Review manifest", *PULSES), seconds=2.25)
    with history:
        history.execute("INSERT INTO thread_turns VALUES ('c333', 'turn', 'completed', ?, 5)",
                        (now,))
    lab.frame(block, "No open turns recorded", absent=("Verify release", *PULSES), seconds=2.25)
    lab.resize(block, 80, 24)
    # Orphan history overflows the real default viewport. Identity remains private.
    with history:
        history.executemany("INSERT INTO thread_turns VALUES (?, 'scroll', 'inProgress', ?, 1)",
                            ((f"x{i:03d}", now - 75) for i in range(26)))
    frame = lab.frame(block, "1/26", "26 quiet", seconds=2.25)
    capacity = sum(line.startswith("▶") for line in frame.splitlines())
    assert 1 < capacity < 26, frame
    assert_private(frame, *(f"x{i:03d}" for i in range(26)))
    lab.key(block, "Down")
    lab.frame(block, "2/26", "26 quiet")
    for _ in range(26 - capacity):
        lab.key(block, "Down")
    lab.frame(block, f"{27 - capacity}/26", "26 quiet")
    lab.key(block, "Up")
    lab.frame(block, f"{26 - capacity}/26", "26 quiet")
    lab.rx("block", "close", "-s", lab.session, block)
    listing = lab.rx("block", "list", "-s", lab.session)
    assert block not in listing and lab.anchor in listing, listing
    print("PASS: native frames, keys, synthetic SQLite watcher, degradation, reload and close")
    return "# Minions session subtitles\n\n" + "\n".join(captures), html


def main():
    with tempfile.TemporaryDirectory(prefix="minions-block-", dir="/tmp") as directory:
        root = Path(directory)
        try:
            with ExitStack() as stack:
                review, html = run(Lab(root, stack))
        except Exception:
            for name in ("rex.log", "watcher.log"):
                log = root / name
                if log.exists():
                    for line in log.read_text().splitlines():
                        if name != "rex.log" or re.search(r"WARN|ERROR", line):
                            print(line, file=sys.stderr)
            raise
    if len(sys.argv) >= 2:
        Path(sys.argv[1]).write_text(review)
    if len(sys.argv) >= 3:
        Path(sys.argv[2]).write_text(html)


if __name__ == "__main__":
    main()
