"""Publish a private activity feed from a local Codex store."""
import argparse
from contextlib import ExitStack, closing, contextmanager
import errno
import fcntl
import hashlib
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
DELEGATION_PATH = re.compile(r"/root(?:/[A-Za-z0-9_-]{1,128})+")
GENERIC_TASKS = {"agent", "worker", "default", "subagent", "unknown"}
RECENT_SECONDS = 86400
RECENT_COUNT = 20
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
    "threads": {"id", "rollout_path", "source"},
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

LATEST_RECENT = """
WITH observations AS (
    SELECT t.thread_id, t.turn_id,
           CASE WHEN t.completed_at > 0 THEN t.status ELSE 'seen' END AS outcome,
           CASE WHEN t.completed_at > 0 THEN t.completed_at
                ELSE coalesce((
                    SELECT CAST(max(completed_at_ms) / 1000 AS INTEGER)
                    FROM thread_items
                    WHERE thread_id = t.thread_id AND turn_id = t.turn_id
                      AND completed_at_ms >= 1000 AND completed_at_ms < :max_ms
                ), t.started_at)
           END AS at
    FROM thread_turns AS t
    WHERE t.status IN ('completed', 'interrupted', 'failed')
), latest AS (
    SELECT *, row_number() OVER (
        PARTITION BY thread_id ORDER BY at DESC, turn_id
    ) AS rank
    FROM observations
    WHERE at > :cutoff AND at > 0 AND at <= :sample
)
SELECT thread_id, turn_id, outcome, at
FROM latest
WHERE rank = 1
ORDER BY at DESC, thread_id, turn_id
"""


class FeedError(Exception):
    pass


class WriterBusy(Exception):
    pass


def valid(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def seconds(value, scale=1):
    if isinstance(value, (int, float)) and 0 < value < (MAX_INTEGER + 1) * scale:
        return int(value // scale)
    return 0


def read_rows(db, query, params=()):
    with closing(db.execute(query, params)) as cursor:
        return cursor.fetchall()


def checked_columns(db, tables):
    available = {}
    for table, required in tables.items():
        columns = {row[1] for row in read_rows(db, f"PRAGMA table_info({table})")}
        if not required <= columns:
            raise FeedError
        available[table] = columns
    return available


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


def label(agent_path, role, fallback):
    if valid(DELEGATION_PATH, agent_path):
        task = agent_path.rsplit("/", 1)[-1]
        if task.lower() not in GENERIC_TASKS and task.strip("_-"):
            prefix = task[:16]
            return prefix if prefix.strip("_-") else task.lstrip("_-")[:16]
    return role if valid(LABEL, role) and role.strip("_-") else fallback


def session_entries(groups, threads):
    return [
        {"id": session, "name": label(*threads[root][1:3], "Main"),
         "at": at, "outcome": outcome}
        for session, (root, at, outcome) in sorted(
            groups.items(), key=lambda entry: (-entry[1][1], entry[0])
        )
    ]


def recent_entries(history, home, cache, threads, parents, archived, opened, sample):
    groups = {}
    for thread, turn, outcome, at in read_rows(history, LATEST_RECENT, {
        "cutoff": sample - RECENT_SECONDS,
        "sample": sample,
        "max_ms": (MAX_INTEGER + 1) * 1000.0,
    }):
        if thread in archived or not valid(IDENTIFIER, thread) or not valid(IDENTIFIER, turn):
            continue
        session, certain, root = ancestry(thread, threads, parents, home, cache)
        if not certain or root in archived or session in opened:
            continue
        first_root, latest_at, latest_outcome = groups.setdefault(
            session, (root, seconds(at), outcome)
        )
        if root < first_root:
            groups[session] = root, latest_at, latest_outcome
    return session_entries(groups, threads)[:RECENT_COUNT]


def snapshot(state, history, home, cache, sample):
    state_columns = checked_columns(state, STATE_COLUMNS)
    history_columns = checked_columns(history, HISTORY_COLUMNS)
    recent_supported = ("archived" in state_columns["threads"]
                        and "completed_at" in history_columns["thread_turns"])
    archive_column = "archived != 0" if recent_supported else "0"
    agent_path_column = "agent_path" if "agent_path" in state_columns["threads"] else "NULL"
    role_column = "agent_role" if "agent_role" in state_columns["threads"] else "NULL"
    threads = {}
    archived = set()
    for thread, path, agent_path, role, source, is_archived in read_rows(
        state, f"SELECT id, rollout_path, {agent_path_column}, {role_column}, source, "
               f"{archive_column} FROM threads"
    ):
        threads[thread] = path, agent_path, role, source
        if is_archived:
            archived.add(thread)
    parents = {}
    for child, parent in read_rows(state, "SELECT child_thread_id, parent_thread_id FROM thread_spawn_edges"):
        if child in parents and parents[child] != parent:
            parents[child] = None
        else:
            parents[child] = parent

    rows = []
    seen = set()
    opened = {}
    for thread, turn, start, item, completed in read_rows(history, LATEST_OPEN):
        if not valid(IDENTIFIER, thread) or not valid(IDENTIFIER, turn) or thread in seen:
            raise FeedError
        seen.add(thread)
        session, certain, root = ancestry(thread, threads, parents, home, cache)
        _, agent_path, role, _ = threads.get(thread, (None, None, None, None))
        name = label(agent_path, role, "Main" if thread == root else "Agent")
        at = seconds(completed, 1000) or seconds(start)
        rows.append({
            "thread": thread,
            "turn": turn,
            "session": session,
            "certain": certain,
            "name": name,
            "item": "Turn start" if item is None else ITEMS.get(item, "Other"),
            "at": at,
        })
        if certain:
            previous_root, previous_at, _ = opened.get(session, (root, at, "open"))
            opened[session] = min(root, previous_root), max(at, previous_at), "open"

    if not recent_supported:
        return rows, None, []
    recent = recent_entries(history, home, cache, threads, parents, archived, opened, sample)
    return rows, session_entries(opened, threads), recent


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

    def poll(self, sample):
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
            self.rows, self.opened, self.recent = snapshot(*self.connections, self.home, self.cache, sample)
            self.versions = versions
            self.refreshed = now
        if tuple(map(file_identity, self.paths)) != identity:
            raise FeedError
        recent = [entry for entry in self.recent if entry["at"] > sample - RECENT_SECONDS]
        return self.rows, self.opened, recent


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
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES):
                raise WriterBusy from error
            raise
        yield folder


def json_bytes(value):
    return json.dumps(value, separators=(",", ":")).encode("ascii")


def feed_identity(home, database, directory):
    paths = (os.fsencode(path.resolve()) for path in (home, database, directory))
    return hashlib.sha256(b"\0".join(paths)).hexdigest()


def encode(sample, health, rows, feed=None, opened=None, recent=()):
    result = json_bytes(dict(version=1, sample=sample, health=health, count=len(rows), rows=rows))
    if len(result) > LIMIT:
        raise FeedError
    if health != "ok" or feed is None:
        return result
    token = b',"feed":' + json_bytes(feed)
    if len(result) + len(token) > LIMIT:
        return result
    result = result[:-1] + token + b"}"
    if opened is None:
        return result
    prefix = result[:-1] + b',"sessions":['
    suffix = b"]}"
    size = len(prefix) + len(suffix)
    if size > LIMIT:
        return result
    entries = []
    for entry in (*opened, *recent):
        encoded = json_bytes(entry)
        size += len(encoded) + bool(entries)
        if size > LIMIT:
            break
        entries.append(encoded)
    return prefix + b",".join(entries) + suffix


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
    db_dir = (args.db_dir or home).expanduser().resolve()
    store = Store(home, db_dir)
    feed = feed_identity(home, db_dir, directory)
    last_success = 0
    try:
        while True:
            started = time.monotonic()
            sample = seconds(time.time())
            try:
                rows, opened, recent = store.poll(sample)
                data = encode(sample, "ok", rows, feed, opened, recent)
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
    except WriterBusy:
        print("The feed already has a writer.", file=sys.stderr)
        return 75
    except (OSError, FeedError, ValueError, RuntimeError):
        print("Could not access the feed directory or start its writer.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
