"""Publish a private activity feed from a local Codex store."""
import argparse
from contextlib import ExitStack, closing, contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import tempfile
import time

LIMIT = 1 << 20
MAX_INTEGER = (1 << 53) - 1
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,128}")
LABEL = re.compile(r"[A-Za-z0-9_-]{1,16}")
ITEMS = {
    "commandExecution": "Command",
    "agentMessage": "Message",
    "userMessage": "Message",
    "fileChange": "File change",
    "mcpToolCall": "Tool",
    "dynamicToolCall": "Tool",
    "collabAgentToolCall": "Tool",
    "webSearch": "Tool",
}

STATE_COLUMNS = {
    "threads": {"id", "rollout_path", "agent_nickname", "agent_role", "source"},
    "thread_spawn_edges": {"child_thread_id", "parent_thread_id"},
}
HISTORY_COLUMNS = {
    "thread_turns": {"thread_id", "turn_id", "status", "started_at", "rollout_ordinal"},
    "thread_items": {"thread_id", "turn_id", "item_type", "completed_at_ms", "rollout_ordinal"},
}

LATEST_OPEN = """
SELECT t.thread_id, t.turn_id, t.started_at, i.item_type, i.completed_at_ms
FROM thread_turns AS t
LEFT JOIN thread_items AS i ON i.rowid = (
    SELECT rowid FROM thread_items
    WHERE thread_id = t.thread_id AND turn_id = t.turn_id
    ORDER BY rollout_ordinal DESC LIMIT 1
)
WHERE t.rollout_ordinal = (
    SELECT max(rollout_ordinal) FROM thread_turns WHERE thread_id = t.thread_id
) AND t.status = 'inProgress'
ORDER BY t.thread_id
"""


class FeedError(Exception):
    pass


def valid(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def seconds(value, scale=1):
    if isinstance(value, (int, float)) and 0 < value < (MAX_INTEGER + 1) * scale:
        return int(value // scale)
    return 0


def read_rows(db, query):
    with closing(db.execute(query)) as cursor:
        return cursor.fetchall()


def check_columns(db, tables):
    for table, required in tables.items():
        columns = {row[1] for row in read_rows(db, f"PRAGMA table_info({table})")}
        if not required <= columns:
            raise FeedError


def connect(path):
    db = sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=0.1)
    try:
        read_rows(db, "PRAGMA query_only = ON")
    except BaseException:
        db.close()
        raise
    return db


def rollout_header(home, path, thread, cache):
    if not isinstance(path, str) or not path:
        return "", ""
    key = thread, path
    if key in cache:
        return cache[key]
    try:
        file = (home / path).resolve(strict=True)
        if not any(home / folder in file.parents for folder in ("sessions", "archived_sessions")):
            return "", ""
        if not file.is_file():
            return "", ""
        with file.open("rb") as stream:
            line = stream.readline(LIMIT)
            if len(line) == LIMIT and not line.endswith(b"\n") and stream.read(1):
                return "", ""
        record = json.loads(line)
        meta = record["payload"]
        if record["type"] == "session_meta" and meta["id"] == thread:
            session = meta.get("session_id", "")
            parent = meta.get("parent_thread_id", "")
            if (session == "" or valid(IDENTIFIER, session)) and (
                parent == "" or parent is None or valid(IDENTIFIER, parent)
            ):
                if session or parent:
                    cache[key] = session, parent or ""
                    return cache[key]
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError):
        pass
    return "", ""


def is_guardian(source):
    try:
        return json.loads(source)["subagent"]["other"] == "guardian"
    except (ValueError, TypeError, KeyError, RecursionError):
        return False


def ancestry(thread, threads, parents, home, cache):
    current = thread
    seen = set()
    while current in threads and current not in seen and valid(IDENTIFIER, current):
        seen.add(current)
        if current in parents:
            current = parents[current]
            continue
        path, _, _, source = threads[current]
        session, parent = rollout_header(home, path, current, cache)
        if parent:
            current = parent
            continue
        if session:
            return session, True, current
        if not is_guardian(source):
            return current, False, None
        break
    return "", False, None


def snapshot(state, history, home, cache):
    check_columns(state, STATE_COLUMNS)
    check_columns(history, HISTORY_COLUMNS)
    threads = {thread: fields for thread, *fields in read_rows(
        state, "SELECT id, rollout_path, agent_nickname, agent_role, source FROM threads"
    )}
    parents = {}
    for child, parent in read_rows(state, "SELECT child_thread_id, parent_thread_id FROM thread_spawn_edges"):
        if child in parents and parents[child] != parent:
            parents[child] = None
        else:
            parents[child] = parent

    rows = []
    seen = set()
    for thread, turn, start, item, completed in read_rows(history, LATEST_OPEN):
        if not valid(IDENTIFIER, thread) or not valid(IDENTIFIER, turn) or thread in seen:
            raise FeedError
        seen.add(thread)
        session, certain, root = ancestry(thread, threads, parents, home, cache)
        _, nickname, role, _ = threads.get(thread, (None, None, None, None))
        name = next((label for label in (nickname, role) if valid(LABEL, label)),
                    "Main" if thread == root else "Agent")
        rows.append({
            "thread": thread,
            "turn": turn,
            "session": session,
            "certain": certain,
            "name": name,
            "item": "Turn start" if item is None else ITEMS.get(item, "Other"),
            "at": seconds(completed, 1000) or seconds(start),
        })
    return rows


def file_identity(path):
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise FeedError
    return info.st_dev, info.st_ino


class Store:
    def __init__(self, home, folder):
        self.home = home
        self.paths = (folder / "state_5.sqlite", folder / "thread_history_1.sqlite")
        self.resources = ExitStack()
        self.close()

    def close(self):
        self.resources.close()
        self.identity = self.versions = None
        self.cache = {}

    def poll(self):
        identity = tuple(map(file_identity, self.paths))
        if identity != self.identity:
            self.close()
            self.connections = tuple(
                self.resources.enter_context(closing(connect(path))) for path in self.paths
            )
            self.identity = identity

        versions = tuple(read_rows(db, "PRAGMA data_version")[0][0] for db in self.connections)
        now = time.monotonic()
        if versions != self.versions or now - self.refreshed >= 30:
            self.rows = snapshot(*self.connections, self.home, self.cache)
            self.versions = versions
            self.refreshed = now
        if tuple(map(file_identity, self.paths)) != identity:
            raise FeedError
        return self.rows


def check_private(fd, kind, mode):
    info = os.fstat(fd)
    if (stat.S_IFMT(info.st_mode) != kind or stat.S_IMODE(info.st_mode) != mode
            or info.st_uid != os.geteuid()):
        raise FeedError


@contextmanager
def writer(directory):
    directory.mkdir(mode=0o700, exist_ok=True)
    with ExitStack() as stack:
        folder = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        stack.callback(os.close, folder)
        check_private(folder, stat.S_IFDIR, 0o700)
        lock = os.open(".watch.lock", os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR | os.O_NONBLOCK,
                       0o600, dir_fd=folder)
        stack.callback(os.close, lock)
        check_private(lock, stat.S_IFREG, 0o600)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield folder


def encode(sample, health, rows):
    result = json.dumps(
        dict(version=1, sample=sample, health=health, count=len(rows), rows=rows),
        separators=(",", ":"),
    ).encode("ascii")
    if len(result) > LIMIT:
        raise FeedError
    return result


def publish(directory, folder, data):
    fd, path = tempfile.mkstemp(prefix=".activity-", dir=directory)
    name = Path(path).name
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(data)
        os.replace(name, "activity.json", src_dir_fd=folder, dst_dir_fd=folder)
    finally:
        try:
            os.unlink(name, dir_fd=folder)
        except FileNotFoundError:
            pass


def watch(args, directory, folder):
    home = args.home.expanduser().resolve()
    db_dir = (args.db_dir or home).expanduser()
    store = Store(home, db_dir)
    last_success = 0
    try:
        while True:
            started = time.monotonic()
            sample = seconds(time.time())
            try:
                data = encode(sample, "ok", store.poll())
            except (OSError, sqlite3.Error, FeedError):
                store.close()
                publish(directory, folder, encode(last_success, "error", []))
                if args.once:
                    print("Could not sample the Codex store.", file=sys.stderr)
                    return 1
            else:
                publish(directory, folder, data)
                last_success = sample
                if args.once:
                    return 0
            time.sleep(max(0, started + 1 - time.monotonic()))
    finally:
        store.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--home", type=Path, default=os.getenv("CODEX_HOME") or "~/.codex")
    parser.add_argument("--db-dir", type=Path, default=os.getenv("CODEX_SQLITE_HOME") or None)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if not args.directory.is_absolute():
        parser.error("--directory must be absolute")
    try:
        with writer(args.directory) as folder:
            return watch(args, args.directory, folder)
    except KeyboardInterrupt:
        return 130
    except (OSError, FeedError, ValueError, RuntimeError):
        print("Could not access the feed directory or start its writer.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
