"""Exercise watcher ownership on disposable Linux Rex API 65 servers."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
import json
import os
from pathlib import Path
import shutil
import signal
import sys
import tempfile
import time

from block_smoke import FLAVOR, REPO, Lab, fixture, stop, until


TASK = "Build ios signed"
RETRY = "Retrying Minions"
COMPATIBILITY = "Update Rex for Minions"


def process_state(pid):
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    except (FileNotFoundError, ProcessLookupError):
        return None
    return fields[0], int(fields[1]), fields[19]


class LifecycleLab(Lab):
    def __init__(self, root, stack):
        super().__init__(root, stack)
        self.home = root / "codex"
        self.history = stack.enter_context(closing(fixture(self.home)))
        self.open_turn("a111")
        self.env["CODEX_HOME"] = str(self.home)
        self.env["MINIONS_PYTHON"] = sys.executable
        self.feed = Path(self.env["HOME"]) / ".rex-minions" / "activity.json"
        self.script = root / "watch.py"
        self.audit = root / "launches"
        implementation = root / "watch_impl.py"
        shutil.copy(REPO / "watch.py", implementation)
        # Record even probes that exit before the next /proc scan.
        self.script.write_text(f"""
import os
from pathlib import Path

with open({str(self.audit)!r}, "a") as log:
    started = Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()[19]
    log.write(f"{{os.getpid()}} {{started}}\\n")
implementation = Path({str(implementation)!r})
exec(compile(implementation.read_bytes(), str(implementation), "exec"))
""")
        stack.callback(self.cleanup)

    def start(self, name, command):
        process = super().start(name, command)
        if name == "rex":
            self.server_process = process
        return process

    def open_turn(self, thread):
        with self.history:
            self.history.execute(
                "INSERT INTO thread_turns VALUES (?, 'turn', 'inProgress', ?, 1)",
                (thread, int(time.time())),
            )

    def second_session(self):
        session = self.rx("new", "second", "--shell=none", "--", "/bin/sleep", "120").strip()
        anchor = self.rx("block", "list", "-s", session).splitlines()[1].split()[1]
        return session, anchor

    def open_panel(self, location=None, resize=True, **options):
        session, anchor = location or (self.session, self.anchor)
        block = self.rx("block", "new", "-s", session, "-b", anchor, FLAVOR,
                        json.dumps({"motion": False, **options})).strip()
        if resize:
            args = {"block_id": block, "args": {"columns": 80, "rows": 24}}
            self.rx("api", "call", "-s", session, "local.minions.resize", json.dumps(args))
        return session, block

    def close_panel(self, panel):
        self.rx("block", "close", "-s", panel[0], panel[1])

    def panel_key(self, panel, key):
        self.rx("send-key", "-s", panel[0], "-b", panel[1], key)

    def panel_frame(self, panel, *words, absent=(), refresh=False):
        def capture():
            if refresh:
                self.panel_key(panel, "Up")
            return self.rx("capture", "-s", panel[0], "-b", panel[1], "--format", "text", "--trim")

        return until(f"frame with {words!r} and without {absent!r}", capture,
                     lambda frame: all(word in frame for word in words) and
                     not any(word in frame for word in (str(self.root), "PRIVATE", *absent)))

    def launches(self):
        if not self.audit.exists():
            return []
        return [(int(pid), started) for pid, started in
                (line.split() for line in self.audit.read_text().splitlines())]

    def tracked(self):
        processes = {}
        for pid, started in self.launches():
            state = process_state(pid)
            if state is not None and state[2] == started:
                processes[pid] = state
        return processes

    def only_writer(self, expected=None, old=None):
        def probe():
            processes = self.tracked()
            live = [pid for pid, state in processes.items() if state[0] != "Z"]
            assert len(live) <= 1, processes
            return live

        return until("one live writer", probe,
                     lambda pids: len(pids) == 1 and pids[0] != old
                     and (expected is None or pids[0] == expected), seconds=15)[0]

    def gone(self, pid):
        until(f"writer {pid} is gone and reaped", self.tracked, lambda children: pid not in children)

    def cleanup(self):
        leftovers = self.tracked()
        if leftovers:
            for pid, state in leftovers.items():
                if state[0] != "Z":
                    os.kill(pid, signal.SIGKILL)
            until("no orphan or zombie watcher", self.tracked, lambda children: not children)
            raise AssertionError(f"watcher cleanup needed after stopping Rex: {leftovers}")

    def publication(self):
        try:
            return self.feed.stat().st_mtime_ns, json.loads(self.feed.read_text())["health"]
        except FileNotFoundError:
            return 0, None

    def published(self, health="ok", after=0):
        return until(f"new {health} publication", self.publication,
                     lambda result: result[0] > after and result[1] == health, seconds=15)[0]

    def manual_writer(self):
        return self.start("manual", [sys.executable, "-B", str(self.script),
                                     "--directory", str(self.feed.parent)])


@contextmanager
def sandbox(name, prepare=None):
    with tempfile.TemporaryDirectory(prefix="minions-life-", dir="/tmp") as directory:
        root = Path(directory)
        try:
            with ExitStack() as stack:
                lab = LifecycleLab(root, stack)
                if prepare:
                    prepare(lab)
                yield lab
        except Exception as error:
            log = root / "rex.log"
            messages = [line for line in log.read_text().splitlines()
                        if "WARN" in line or "ERROR" in line] if log.exists() else []
            raise AssertionError("\n".join([f"Scenario: {name}", *messages[-15:]])) from error


def real_lifecycle():
    with sandbox("Rex and process lifetime") as lab:
        lab.server()
        assert not lab.launches()
        second = lab.second_session()
        with ThreadPoolExecutor(max_workers=2) as pool:
            future = pool.submit(lab.open_panel, second)
            first = lab.open_panel()
            last = future.result()
        writer = lab.only_writer()
        lab.panel_frame(first, TASK)
        lab.panel_frame(last, TASK)
        assert len(lab.launches()) == 1, lab.launches()
        lab.panel_key(last, "s")
        lab.panel_frame(last, "Search")
        lab.panel_key(last, "Escape")
        lab.panel_frame(last, TASK, absent=("Search",))
        lab.close_panel(first)

        lab.rx("window", "new", "-s", last[0], "hide-minions", "--shell=none",
               "--", "/bin/sleep", "120")
        before = lab.published()
        lab.open_turn("b223")
        lab.published(after=before)
        lab.panel_frame(last, "Review manifest", refresh=True)
        assert lab.only_writer() == writer and len(lab.launches()) == 1

        before = lab.published()
        lab.rx("config", "reload")
        lab.published(after=before)
        assert lab.only_writer() == writer and len(lab.launches()) == 1

        def replacement(action):
            previous = lab.only_writer()
            count = len(lab.launches())
            action()
            lab.gone(previous)
            current = lab.only_writer(old=previous)
            lab.published(after=lab.publication()[0])
            lab.panel_frame(last, "Review manifest", refresh=True)
            assert len(lab.launches()) == count + 1, lab.launches()
            return current

        def reload_changed():
            with (lab.root / "minions.lua").open("a") as plugin:
                plugin.write("\n-- Lifecycle reload\n")
            lab.rx("config", "reload")

        writer = replacement(reload_changed)
        writer = replacement(lambda: lab.rx("api", "call", "server.plugin_restart",
                                            '{"name":"minions"}'))
        writer = replacement(lambda: os.kill(writer, signal.SIGKILL))
        plugin = lab.tracked()[writer][1]
        assert process_state(plugin)[1] == lab.server_process.pid
        assert str(lab.root).encode() in Path(f"/proc/{plugin}/cmdline").read_bytes()
        writer = replacement(lambda: os.kill(plugin, signal.SIGKILL))

        lab.close_panel(last)
        last = lab.open_panel(second, resize=False)
        lab.gone(writer)
        writer = lab.only_writer(old=writer)
        lab.published(after=lab.publication()[0])
        lab.close_panel(last)
        lab.gone(writer)
        for _ in range(8):
            lab.close_panel(lab.open_panel(second, resize=False))
        time.sleep(0.25)
        until("rapid close leaves no child", lab.tracked, lambda pids: not pids)

        last = lab.open_panel(second)
        writer = lab.only_writer()
        lab.panel_frame(last, TASK)
        lab.rx("server", "stop")
        lab.server_process.wait(timeout=10)
        lab.gone(writer)
    print("PASS: shared cross-session demand, picker, hidden updates, restart, reload and shutdown",
          flush=True)


def manual_contention():
    with sandbox("advancing manual writer and takeover") as lab:
        database = lab.home / "state_5.sqlite"
        offline = database.with_suffix(".offline")
        lab.server()
        manual = lab.manual_writer()
        lab.published()
        panel = lab.open_panel()
        lab.panel_frame(panel, TASK)
        launches = until("initial lock probe", lab.launches, lambda rows: len(rows) == 2)
        lab.gone(launches[-1][0])
        for health in ("ok", "error"):
            if health == "error":
                database.rename(offline)
            beat = lab.published(health)
            deadline = time.monotonic() + 7
            while time.monotonic() < deadline:
                beat = lab.published(health, after=beat)
                assert len(lab.launches()) == 2, lab.launches()
                lab.only_writer(expected=manual.pid)
        lab.panel_frame(panel, "History unavailable", TASK, absent=(RETRY,), refresh=True)
        lab.close_panel(panel)
        lab.published("error", after=beat)
        assert lab.only_writer() == manual.pid
        panel = lab.open_panel()
        launches = until("probe after reopening", lab.launches, lambda rows: len(rows) == 3)
        lab.gone(launches[-1][0])
        assert lab.only_writer() == manual.pid
        stop(manual)
        current = lab.only_writer(old=manual.pid)
        lab.published("error", after=lab.publication()[0])
        offline.rename(database)
        lab.published("ok")
        lab.panel_frame(panel, TASK)
        assert lab.only_writer() == current
        lab.close_panel(panel)
        lab.gone(current)
    print("PASS: healthy and error-only manual publication, survival and automatic takeover", flush=True)


def recover_failures():
    with sandbox("missing helper, unsafe directory and lost SQLite") as lab:
        python = lab.root / "private-python"
        lab.env["MINIONS_PYTHON"] = str(python)
        helper = lab.script.with_suffix(".offline")
        lab.script.rename(helper)
        lab.feed.parent.mkdir(mode=0o700)
        lab.feed.parent.chmod(0o755)
        lab.server()
        panel = lab.open_panel()
        lab.panel_frame(panel, "Check Minions Python")
        assert not lab.launches()
        python.symlink_to(sys.executable)
        lab.panel_frame(panel, "Check Minions watch.py", refresh=True)
        assert not lab.launches()
        helper.rename(lab.script)
        lab.panel_frame(panel, RETRY, refresh=True)
        until("unsafe directory was rejected", lab.launches, bool)
        until("failed start reaped", lab.tracked, lambda pids: not pids)
        assert not lab.feed.exists()
        lab.feed.parent.chmod(0o700)
        lab.published()
        lab.panel_frame(panel, TASK, refresh=True)
        current = lab.only_writer()
        launches = lab.launches()
        database = lab.home / "state_5.sqlite"
        offline = database.with_suffix(".offline")
        database.rename(offline)
        beat = lab.published("error")
        lab.published("error", after=beat)
        lab.panel_frame(panel, "History unavailable", TASK, absent=(RETRY,), refresh=True)
        offline.rename(database)
        lab.published()
        lab.panel_frame(panel, TASK, absent=("History unavailable",), refresh=True)
        assert lab.only_writer() == current and lab.launches() == launches
        lab.close_panel(panel)
        lab.gone(current)
    print("PASS: prerequisite, permissions and SQLite recovery with owned-process preservation", flush=True)


DETERMINISTIC_PROBE = """
local actual_rex = rex
local rex = setmetatable({}, { __index = actual_rex })
local timers, events = {}, {}
local now, result, sleeping, live = 100, "failure", false, false
local feed_mtime
rex.fs = setmetatable({}, { __index = actual_rex.fs })
rex.fs.stat = function(path)
    if path:match("/%.rex%-minions/activity%.json$") then
        return feed_mtime and { kind = "file", mtime = feed_mtime }
    end
    return actual_rex.fs.stat(path)
end
rex.time = setmetatable({ now = function() return now end }, { __index = actual_rex.time })
rex.after = function(delay, callback)
    timers[#timers + 1] = { delay = delay, callback = callback }
end
rex.sleep = function(delay)
    if delay == 0.25 then
        actual_rex.sleep(0.02)
        return
    end
    assert(delay == 1, "unexpected wait recovery delay")
    sleeping = true
    while sleeping do actual_rex.sleep(0.02) end
end
local function event(value)
    events[#events + 1] = value
end
rex.exec = setmetatable({}, { __index = actual_rex.exec })
rex.exec.start = function(argv, options)
    assert(not live, "overlapping owned children")
    assert(#argv == 5 and argv[2] == "-B" and argv[4] == "--directory")
    assert(options.stdout == false and options.stderr == false)
    live = true
    event("start")
    return {
        running = function() return result == "hold" end,
        kill = function()
            assert(live, "killed a reaped child")
            event("kill")
        end,
        wait = function()
            assert(live, "wait after reap")
            event("wait")
            if result == "throw" then
                error("PRIVATE wait failure")
            end
            live = false
            event("reap")
            if result == "nil_result" then return nil end
            if result == "bad_code" then return { code = "75" } end
            if result == "busy" then return { code = 75 } end
            return { code = result == "failure" and 1 or -1 }
        end,
    }
end

local function fire(timer)
    now = now + timer.delay
    actual_rex.after(0, timer.callback)
end

local stale
local methods = {
    state = function()
        local delays = {}
        for i, timer in ipairs(timers) do delays[i] = tostring(timer.delay) end
        return { delays = table.concat(delays, ","), events = table.concat(events, ",") }
    end,
    fire = function() fire(assert(table.remove(timers, 1))) end,
    save_timer = function() stale = assert(table.remove(timers, 1)) end,
    fire_stale = function() fire(assert(stale)) end,
    wake = function()
        assert(sleeping)
        now = now + 1
        sleeping = false
    end,
    advance = function() now = now + 60 end,
    nil_result = function() result = "nil_result" end,
    bad_code = function() result = "bad_code" end,
    throw = function() result = "throw" end,
    fail = function() result = "failure" end,
    busy = function() result = "busy" end,
    publish = function() feed_mtime = now end,
    hold = function() result = "hold" end,
    complete = function()
        assert(live and result == "hold")
        result = "killed"
    end,
}
actual_rex.block_type {
    name = "local.watchertest.probe", title = "Watcher probe", methods = methods,
}
rex.block_type = function(spec)
    local create = spec.create
    spec.methods = spec.methods or {}
    spec.methods.recreate = function(self) create(self) end
    actual_rex.block_type(spec)
end
"""


def deterministic_supervision():
    with sandbox("controlled timers and wait outcomes") as lab:
        def prepare(plugin):
            plugin.write_text(DETERMINISTIC_PROBE + plugin.read_text())

        probe_type = "local.watchertest.probe"
        lab.server(plugins=(("minions", probe_type),), prepare=prepare)
        probe = lab.new(probe_type)

        def call(method, block=probe):
            return json.loads(lab.rx("block", "call", *lab.target(block), method))

        events = []

        def state(delays=(), added=()):
            events.extend(added)
            expected = {"delays": ",".join(map(str, delays)), "events": ",".join(events)}
            until(f"probe state {expected}", lambda: call("state"),
                  lambda actual: actual == expected, seconds=3)

        def close(panel):
            lab.close_panel(panel)

        start = ("start", "wait", "reap")
        first = lab.open_panel()
        state((0.05,))
        lab.panel_frame(first, "Starting Minions")
        call("recreate", first[1])
        state((0.05,))
        call("fire")
        state((1,), start)
        lab.panel_frame(first, RETRY, refresh=True)
        for delay in (2, 4, 8, 16, 30, 30):
            call("fire")
            state((delay,), start)
        call("hold")
        call("fire")
        state(added=("start",))
        call("advance")
        call("complete")
        state((1,), ("wait", "reap"))

        # A pending retry from a closed lifetime cannot launch during a new one.
        call("save_timer")
        close(first)
        second = lab.open_panel()
        call("fire_stale")
        state((0.05,))
        call("nil_result")
        call("fire")
        state(added=start)
        lab.panel_frame(second, COMPATIBILITY, refresh=True)
        call("advance")
        another = lab.open_panel()
        call("recreate", second[1])
        close(another)
        state()
        lab.panel_frame(second, COMPATIBILITY, refresh=True)
        close(second)

        third = lab.open_panel()
        call("bad_code")
        call("fire")
        state(added=start)
        call("advance")
        lab.panel_frame(third, COMPATIBILITY, refresh=True)
        state()
        close(third)

        fourth = lab.open_panel()
        call("throw")
        call("fire")
        state(added=("start", "wait", "kill", "wait"))
        call("fail")
        call("wake")
        state((1,), ("kill", "wait", "reap"))
        call("hold")
        call("fire")
        state(added=("start",))
        close(fourth)
        state(added=("kill",))
        last = lab.open_panel()
        state()
        call("complete")
        state((0.05,), ("wait", "reap"))
        call("hold")
        call("fire")
        state(added=("start",))
        close(last)
        call("complete")
        state(added=("kill", "wait", "reap"))
        stale_feed = lab.open_panel()
        call("busy")
        call("fire")
        state((2,), start)
        for retry_delay in (1, 2):
            for expected_delay in (2, 2, retry_delay):
                call("fire")
                state((expected_delay,))
            call("fire")
            state((2,), start)
        call("publish")
        call("fire")
        state((2,))
        call("publish")
        call("fire")
        state((2,))
        for expected_delay in (2, 2, 1):
            call("fire")
            state((expected_delay,))
        close(stale_feed)
        assert not lab.launches()
    print("PASS: deterministic backoff, reset, stale timers, wait compatibility and ordered reaping",
          flush=True)


if __name__ == "__main__":
    for test in (deterministic_supervision, real_lifecycle, manual_contention, recover_failures):
        test()
