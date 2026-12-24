"""Exercise Minions against the installed Rex server inside the test container."""

from contextlib import closing
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time

from block_smoke import FLAVOR, fixture, until
from lifecycle_smoke import process_state


PLUGIN = Path("/plugin")
ENDPOINT = "unix:///data/rex.sock"
PYTHON = "/usr/bin/python3"
HOME = Path(os.environ["HOME"])
CODEX = Path(os.environ["CODEX_HOME"])
FEED = HOME / ".rex-minions" / "activity.json"
RESTART = HOME / "restart.json"


def rx(*args, check=True):
    command = ["rex", "-S", ENDPOINT, "--autostart=false", "--timeout=2s", *args]
    result = subprocess.run(command, capture_output=True, text=True, timeout=4)
    if check and result.returncode:
        raise AssertionError(f"{args}: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout.strip() if result.returncode == 0 else ""


def ready():
    assert os.geteuid() != 0, "container probe is running as root"
    assert os.statvfs(PLUGIN).f_flag & os.ST_RDONLY, "plugin mount is writable"
    private(HOME, 0o700, stat.S_ISDIR)
    with tempfile.TemporaryFile(dir=HOME):
        pass
    rx("config", "check", str(PLUGIN / "init.lua"))
    until("Minions block type available", lambda: rx("block", "types", check=False),
          lambda listing: re.search(re.escape(FLAVOR) + r"\s+.*\bavailable\b", listing),
          seconds=25)


def private(path, mode, kind):
    info = path.lstat()
    assert kind(info.st_mode), f"{path}: unexpected file type"
    assert info.st_uid == os.geteuid(), (path, info.st_uid, os.geteuid())
    assert stat.S_IMODE(info.st_mode) == mode, (path, oct(stat.S_IMODE(info.st_mode)))


def writers():
    helper = os.fsencode(PLUGIN / "watch.py")
    running = []
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            args = path.read_bytes().split(b"\0")
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
        if helper not in args:
            continue
        pid = int(path.parent.name)
        state = process_state(pid)
        if state is not None and state[0] != "Z":
            running.append((pid, state[2]))
    return running


def sole_writer(expected=None):
    def read():
        running = writers()
        assert len(running) <= 1, f"concurrent watchers: {running}"
        return running

    return until(f"one writer (expected {expected})", read,
                 lambda running: len(running) == 1 and
                 (expected is None or running == [expected]), seconds=15)[0]


def writer_gone(writer):
    pid, ticks = writer

    def gone(state):
        return state is None or state[2] != ticks

    until(f"writer {writer} to be reaped", lambda: process_state(pid), gone, seconds=15)


def no_writers_for_interval(*, cold=False):
    # Observe through a complete poll interval. A short-lived real watcher
    # would also leave its directory behind, including on startup failure.
    deadline = time.monotonic() + 1.2
    while True:
        running = writers()
        assert not running, f"unexpected watchers: {running}"
        if cold:
            assert not FEED.parent.exists(), f"watcher created {FEED.parent}"
        if time.monotonic() >= deadline:
            return
        time.sleep(0.08)


def sample():
    try:
        data = json.loads(FEED.read_text())
    except FileNotFoundError:
        return None
    return data.get("sample") if data.get("health") == "ok" else None


def advanced(after=None):
    return until(f"healthy feed sample after {after}", sample,
                 lambda value: type(value) is int and (after is None or value > after),
                 seconds=15)


def change_turn(history, current, previous=None):
    with history:
        now = int(time.time())
        if previous is not None:
            history.execute("INSERT INTO thread_turns VALUES (?, 'turn', 'completed', ?, 2)",
                            (previous, now))
        history.execute("INSERT INTO thread_turns VALUES (?, 'turn', 'inProgress', ?, 1)",
                        (current, now))


def new_session():
    return rx("new", "docker-probe", "--shell=none", "--keep-open",
              "--", "/bin/sleep", "180")


def blocks(session):
    return rx("block", "list", "-s", session, "--quiet", "--short=false").splitlines()


def open_panel(session, options=None):
    anchor, = blocks(session)
    args = () if options is None else (json.dumps(options),)
    block = rx("block", "new", "-s", session, "-b", anchor, FLAVOR, *args)
    request = {"block_id": block, "args": {"columns": 80, "rows": 24}}
    rx("api", "call", "-s", session, "local.minions.resize", json.dumps(request))
    return block


def frame(session, block, task, *, absent=None):
    def capture():
        # A key refreshes the frame even if no client has ever attached.
        rx("send-key", "-s", session, "-b", block, "Up")
        return rx("capture", "-s", session, "-b", block, "--format", "text", "--trim")

    return until(f"panel {block} showing {task}", capture,
                 lambda display: task in display and (absent is None or absent not in display),
                 seconds=15)


def close_panel(session, block):
    rx("block", "close", "-s", session, block)
    until(f"panel {block} closed", lambda: blocks(session), lambda ids: block not in ids)


def cold():
    no_writers_for_interval(cold=True)
    with closing(fixture(CODEX)) as history:
        change_turn(history, "a111")

    session = new_session()
    now = int(time.time())
    external = json.dumps({"version": 1, "health": "ok", "sample": now, "count": 1,
                           "rows": [{"thread": "external", "turn": "turn",
                                     "session": "fixture", "certain": True,
                                     "name": "external_fixture", "item": "Turn start",
                                     "at": now}]})
    FEED.parent.mkdir(mode=0o700)
    FEED.write_text(external)
    FEED.chmod(0o600)
    block = open_panel(session, {"external": True})
    frame(session, block, "External fixture")
    no_writers_for_interval()
    close_panel(session, block)
    assert FEED.read_text() == external, "external panel's fixture was overwritten"
    assert list(FEED.parent.iterdir()) == [FEED], "external panel created watcher files"
    FEED.unlink()
    FEED.parent.rmdir()

    block = open_panel(session)
    writer = sole_writer()
    before = advanced()
    frame(session, block, "Build ios signed")
    private(FEED.parent, 0o700, stat.S_ISDIR)
    for path in (FEED, FEED.with_name(".watch.lock")):
        private(path, 0o600, stat.S_ISREG)

    rx("config", "reload")
    advanced(before)
    sole_writer(writer)
    frame(session, block, "Build ios signed")

    rx("api", "call", "server.plugin_restart", '{"name":"minions"}')
    writer_gone(writer)
    replacement = sole_writer()
    assert replacement != writer, (writer, replacement)
    advanced(advanced())
    frame(session, block, "Build ios signed")
    sole_writer(replacement)
    RESTART.write_text(json.dumps({"session": session, "block": block, "writer": replacement}))
    print(f"PASS cold: saved session {session}, panel {block}, writer {replacement}", flush=True)


def restored():
    record = json.loads(RESTART.read_text())
    session, block = record["session"], record["block"]
    previous = tuple(record["writer"])
    until("saved session restored", lambda: rx("list", "--quiet", "--short=false").splitlines(),
          lambda ids: session in ids, seconds=15)
    until("saved panel restored", lambda: blocks(session), lambda ids: block in ids, seconds=15)
    info = json.loads(rx("block", "inspect", "-s", session, block, "--json"))
    assert info["block"]["flavor"] == FLAVOR, info
    writer = sole_writer()
    assert writer != previous, f"writer identity unchanged across server restart: {writer}"
    writer_gone(previous)
    before = advanced()
    frame(session, block, "Build ios signed")

    with closing(sqlite3.connect(CODEX / "thread_history_1.sqlite")) as history:
        change_turn(history, "b223", previous="a111")
    advanced(before)
    frame(session, block, "Review manifest", absent="Build ios signed")
    sole_writer(writer)
    close_panel(session, block)
    writer_gone(writer)
    no_writers_for_interval()
    print(f"PASS restored: updated saved panel {block}, writer {previous} -> {writer}, "
          "last close reaped writer", flush=True)


def rollback():
    no_writers_for_interval()
    before = sample()
    with subprocess.Popen([PYTHON, "-B", str(PLUGIN / "watch.py"),
                           "--directory", str(FEED.parent)]) as manual:
        try:
            writer = sole_writer()
            assert writer[0] == manual.pid, (writer, manual.pid)
            before = advanced(before)
            session = new_session()
            block = open_panel(session, {"path": str(FEED)})
            frame(session, block, "Review manifest")
            with closing(sqlite3.connect(CODEX / "thread_history_1.sqlite")) as history:
                change_turn(history, "c333", previous="b223")
            advanced(before)
            frame(session, block, "Verify release", absent="Review manifest")
            close_panel(session, block)
            advanced(advanced())
            sole_writer(writer)
            assert manual.poll() is None, manual.returncode
        finally:
            if manual.poll() is None:
                # v0.5.2 handles KeyboardInterrupt to close the store and release its lock.
                manual.send_signal(signal.SIGINT)
                try:
                    manual.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    manual.kill()
                    raise
    assert manual.returncode == 130, f"manual writer exit status: {manual.returncode}"
    writer_gone(writer)
    no_writers_for_interval()
    print("PASS rollback: v0.5.2 panel refreshed and its manual writer survived panel close",
          flush=True)


if __name__ == "__main__":
    phase, = sys.argv[1:]
    phases = {"cold": cold, "restored": restored, "rollback": rollback}
    probe = phases[phase]
    print(f"Running {phase} probe", flush=True)
    ready()
    probe()
