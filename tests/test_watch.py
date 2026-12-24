"""Black-box watcher checks against disposable synthetic Codex stores."""

import contextlib
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import watch


WATCH = Path(__file__).resolve().parents[1] / "watch.py"
PRIVATE = "synthetic-private-payload"
STATE_SCHEMA = """
CREATE TABLE threads (
    id TEXT PRIMARY KEY, rollout_path TEXT, agent_role TEXT, archived INTEGER,
    parent_thread_id TEXT, source TEXT, agent_nickname TEXT, cwd TEXT, title TEXT,
    agent_path TEXT
);
CREATE TABLE thread_spawn_edges (
    parent_thread_id TEXT, child_thread_id TEXT PRIMARY KEY
);
"""
HISTORY_SCHEMA = """
CREATE TABLE thread_turns (
    thread_id TEXT, turn_id TEXT, root_turn_id TEXT, status TEXT,
    started_at INTEGER, rollout_ordinal INTEGER, completed_at INTEGER
);
CREATE TABLE thread_items (
    thread_id TEXT, turn_id TEXT, item_type TEXT, completed_at_ms INTEGER,
    rollout_ordinal INTEGER, item_json TEXT
);
CREATE INDEX turns_by_thread ON thread_turns (thread_id, rollout_ordinal);
CREATE INDEX items_by_turn ON thread_items (thread_id, turn_id, rollout_ordinal);
"""


class WatchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.home = self.base / "home"
        self.sessions = self.home / "sessions"
        self.sessions.mkdir(parents=True)
        self.archive = self.home / "archived_sessions"
        self.archive.mkdir()
        self.db_dir = self.base / "db"
        self.db_dir.mkdir()
        self.output = self.base / "output"
        self.snapshot = self.output / "activity.json"
        self.state_path = self.db_dir / "state_5.sqlite"
        self.history_path = self.db_dir / "thread_history_1.sqlite"
        self.state = self.database(self.state_path, STATE_SCHEMA)
        self.history = self.database(self.history_path, HISTORY_SCHEMA)
        self.timestamp = int(time.time()) - 10
        self.env = {
            **os.environ,
            "CODEX_HOME": str(self.base / "unused-home"),
            "CODEX_SQLITE_HOME": str(self.base / "unused-db"),
        }

    def database(self, path, schema):
        conn = sqlite3.connect(path)
        self.addCleanup(conn.close)
        conn.executescript(schema)
        return conn

    def thread(self, thread, *, parent=None, session=None, archived=False,
               path=None, nickname=None, role=None, source="cli", agent_path=None):
        if path is None:
            path = (self.archive if archived else self.sessions) / (thread + ".jsonl")
        if session is not None:
            path.write_text(json.dumps({
                "type": "session_meta",
                "payload": {"id": thread, "session_id": session, "cwd": PRIVATE},
            }) + "\n" + PRIVATE + "\n", encoding="utf-8")
        self.state.execute(
            "INSERT INTO threads VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (thread, str(path), role, archived, parent, source, nickname, PRIVATE, PRIVATE, agent_path),
        )
        if parent is not None:
            self.state.execute("INSERT INTO thread_spawn_edges VALUES (?, ?)", (parent, thread))

    def turn(self, thread, turn, ordinal=1, status="inProgress", started=None,
             root_turn=None, completed=None):
        self.history.execute(
            "INSERT INTO thread_turns VALUES (?, ?, ?, ?, ?, ?, ?)",
            (thread, turn, root_turn, status,
             self.timestamp if started is None else started, ordinal, completed),
        )

    def item(self, thread, turn, ordinal, kind, completed):
        self.history.execute(
            "INSERT INTO thread_items VALUES (?, ?, ?, ?, ?, ?)",
            (thread, turn, kind, completed, ordinal, PRIVATE),
        )

    def commit_fixtures(self):
        self.state.commit()
        self.history.commit()

    def command(self, *, use_env=False, once=False):
        args = [sys.executable, "-B", str(WATCH), "--directory", str(self.output)]
        if not use_env:
            args += ["--home", str(self.home), "--db-dir", str(self.db_dir)]
        if once:
            args.append("--once")
        return args

    def once(self, *, success=True, use_env=False):
        self.commit_fixtures()
        env = self.env
        if use_env:
            env = {**env, "CODEX_HOME": str(self.home), "CODEX_SQLITE_HOME": str(self.db_dir)}
        result = subprocess.run(
            self.command(once=True, use_env=use_env), env=env, capture_output=True,
            text=True, timeout=10,
        )
        self.assert_private(result.stdout + result.stderr)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result

    @contextlib.contextmanager
    def running_watcher(self):
        self.commit_fixtures()
        with subprocess.Popen(
            self.command(), env=self.env, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True,
        ) as child:
            try:
                yield child
            finally:
                if child.poll() is None:
                    child.terminate()
                try:
                    stdout, stderr = child.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    stdout, stderr = child.communicate(timeout=3)
                self.assert_private(stdout + stderr)

    def assert_private(self, contents):
        self.assertNotIn(PRIVATE, contents)
        self.assertNotIn(str(self.base), contents)
        self.assertNotIn("LegacyNick", contents)
        self.assertNotIn("private-hierarchy", contents)
        self.assertNotIn("/root/", contents)

    def read(self):
        raw = self.snapshot.read_text(encoding="utf-8")
        self.assert_private(raw)
        self.assertLessEqual(len(raw.encode("utf-8")), 1024 * 1024)
        snapshot = json.loads(raw)
        required = {"version", "sample", "health", "count", "rows"}
        self.assertTrue(required <= set(snapshot) <= required | {"feed", "sessions"})
        self.assertEqual(snapshot["version"], 1)
        self.assertIn(snapshot["health"], {"ok", "error"})
        self.assertIs(type(snapshot["sample"]), int)
        self.assertGreaterEqual(snapshot["sample"], 0)
        self.assertIs(type(snapshot["count"]), int)
        self.assertIsInstance(snapshot["rows"], list)
        self.assertEqual(snapshot["count"], len(snapshot["rows"]))
        self.assertEqual(snapshot["count"], len(self.rows(snapshot)))
        if snapshot["health"] == "error":
            self.assertEqual(set(snapshot), required)
            self.assertEqual(snapshot["rows"], [])
        elif "feed" in snapshot:
            self.assertRegex(snapshot["feed"], r"\A[a-f0-9]{64}\Z")
        ids = set()
        for entry in snapshot.get("sessions", []):
            self.assertEqual(set(entry), {"id", "name", "at", "outcome"})
            self.assertRegex(entry["id"], r"\A[A-Za-z0-9_-]{1,128}\Z")
            self.assertNotIn(entry["id"], ids)
            ids.add(entry["id"])
            self.assertRegex(entry["name"], r"\A[A-Za-z0-9_-]{1,16}\Z")
            self.assertIn(entry["outcome"], {"open", "seen", "completed", "interrupted", "failed"})
            self.assertIs(type(entry["at"]), int)
            self.assertLessEqual(0, entry["at"])
            self.assertLessEqual(entry["at"], 2**53 - 1)
        for row in snapshot["rows"]:
            self.assertEqual(set(row), {"thread", "turn", "session", "certain", "name", "item", "at"})
            for key in ("thread", "turn"):
                self.assertRegex(row[key], r"\A[A-Za-z0-9_-]{1,128}\Z")
            self.assertRegex(row["session"], r"\A[A-Za-z0-9_-]{0,128}\Z")
            self.assertIs(type(row["certain"]), bool)
            if not row["session"]:
                self.assertFalse(row["certain"])
            self.assertRegex(row["name"], r"\A[A-Za-z0-9_-]{1,16}\Z")
            self.assertIn(row["item"], {"Turn start", "Command", "Message", "File change", "Tool", "Other"})
            self.assertIs(type(row["at"]), int)
            self.assertLessEqual(0, row["at"])
            self.assertLessEqual(row["at"], 2**53 - 1)
        return snapshot

    @staticmethod
    def rows(snapshot):
        return {row["thread"]: row for row in snapshot["rows"]}

    def wait_for(self, child, predicate):
        deadline = time.monotonic() + 8
        last = None
        while time.monotonic() < deadline:
            self.assertIsNone(child.poll(), "watcher exited during polling")
            try:
                last = self.read()
            except FileNotFoundError:
                pass
            else:
                if predicate(last):
                    return last
            time.sleep(0.05)
        self.fail(f"watcher did not publish expected snapshot; last sample was {last}")

    def test_latest_turns_items_and_identity(self):
        root_a, root_b = "aabbcc00-root-a", "aabbcc00-root-b"
        self.thread(root_a, session="same-prefix-session-a")
        self.thread(root_b, session="same-prefix-session-b", archived=True)
        self.thread("child", parent=root_a, nickname="LegacyNick", agent_path="/root/scout")
        self.thread("nested", parent="child", role="Tester")
        self.thread("missing-header")
        self.thread("missing-parent", parent="absent")
        self.thread("cycle-a", parent="cycle-b")
        self.thread("cycle-b", parent="cycle-a")
        self.thread("guardian", source='{"subagent":{"other":"guardian"}}')
        self.thread("state-only", session="unused-session")
        self.turn(root_a, "shared-turn", status="completed")
        self.turn(root_b, "shared-turn")
        self.turn("guardian", "guard-turn", root_turn="shared-turn")
        self.turn("child", "old", status="completed")
        self.turn("child", "new", ordinal=2, root_turn="shared-turn")
        self.turn("nested", "nested-turn", started=self.timestamp + 3600)
        for thread in ("missing-header", "missing-parent", "cycle-a", "orphan"):
            self.turn(thread, "open")
        self.turn("unknown-time", "open", started=None)
        self.history.execute("UPDATE thread_turns SET started_at = NULL WHERE thread_id = 'unknown-time'")
        self.item("child", "new", 3, "commandExecution", (self.timestamp + 5) * 1000)
        self.item("child", "new", 4, "agentMessage", (self.timestamp + 2) * 1000 + 999)
        self.item(root_b, "shared-turn", 2, "commandExecution", (self.timestamp + 4) * 1000)
        self.item(root_b, "shared-turn", 3, "commandExecution", None)
        self.item("orphan", "open", 2, PRIVATE, self.timestamp * 1000)
        for status in ("completed", "interrupted", "failed", "cancelled", "unknown"):
            self.turn(status, "superseded")
            self.turn(status, "final", ordinal=2, status=status)

        self.once(use_env=True)
        snapshot = self.read()
        self.assertEqual(snapshot["health"], "ok")
        rows = self.rows(snapshot)
        self.assertEqual(set(rows), {
            root_b, "child", "nested", "missing-header", "missing-parent",
            "cycle-a", "guardian", "orphan", "unknown-time",
        })
        self.assertEqual((rows[root_b]["session"], rows[root_b]["certain"], rows[root_b]["name"]),
                         ("same-prefix-session-b", True, "Main"))
        self.assertEqual((rows[root_b]["item"], rows[root_b]["at"]),
                         ("Command", self.timestamp))
        self.assertEqual((rows["child"]["session"], rows["child"]["certain"],
                          rows["child"]["turn"], rows["child"]["name"],
                          rows["child"]["item"], rows["child"]["at"]),
                         ("same-prefix-session-a", True, "new", "scout",
                          "Message", self.timestamp + 2))
        self.assertEqual((rows["nested"]["session"], rows["nested"]["certain"],
                          rows["nested"]["name"]), ("same-prefix-session-a", True, "Tester"))
        self.assertEqual(rows["nested"]["at"], self.timestamp + 3600)
        for thread in ("missing-header", "missing-parent", "cycle-a", "guardian", "orphan"):
            self.assertFalse(rows[thread]["certain"], thread)
        self.assertEqual(rows["orphan"]["session"], "")
        self.assertEqual(rows["orphan"]["item"], "Other")
        self.assertEqual(rows["unknown-time"]["at"], 0)
        self.assertEqual(snapshot["sessions"], [
            {"id": "same-prefix-session-a", "name": "Main", "at": self.timestamp + 3600,
             "outcome": "open"},
            {"id": "same-prefix-session-b", "name": "Main", "at": self.timestamp,
             "outcome": "open"},
        ])

    def test_rollout_header_validation(self):
        outside = self.base / "outside.jsonl"
        self.thread("outside", path=outside, session="outside-session")
        linked = self.sessions / "linked.jsonl"
        linked.symlink_to(outside)
        self.thread("linked", path=linked)
        self.thread("wrong")
        (self.sessions / "wrong.jsonl").write_text(
            '{"type":"session_meta","payload":{"id":"other","session_id":"wrong-session"}}\n',
            encoding="utf-8",
        )
        self.thread("oversized")
        (self.sessions / "oversized.jsonl").write_text(
            '{"type":"session_meta","payload":{"id":"oversized","session_id":"big-session"}}'
            + " " * (1024 * 1024) + "\n", encoding="utf-8",
        )
        self.thread("malformed")
        (self.sessions / "malformed.jsonl").write_text("{\n", encoding="utf-8")
        for thread in ("outside", "linked", "wrong", "oversized", "malformed"):
            self.turn(thread, "open")
        self.once()
        rows = self.rows(self.read())
        self.assertEqual(set(rows), {"outside", "linked", "wrong", "oversized", "malformed"})
        for thread, row in rows.items():
            self.assertFalse(row["certain"], thread)
            self.assertIn(row["session"], ("", thread))

    def test_task_paths_use_final_segment_and_keep_duplicate_thread_ids(self):
        task = "Build_task-1234567890"
        self.thread("root", session="session", nickname="LegacyNick", role="Reviewer",
                    agent_path="/root/private-hierarchy/Theme_task")
        for thread in ("child-a", "child-b"):
            self.thread(thread, parent="root", role="Reviewer",
                        agent_path=f"/root/private-hierarchy/{task}")
            self.turn(thread, "open")
        self.thread("uncertain", agent_path="/root/private-hierarchy/Uncertain")
        self.turn("uncertain", "open")
        self.thread("separator-prefix", parent="root", agent_path="/root/" + "_" * 17 + "task")
        self.turn("separator-prefix", "open")
        self.once()
        snapshot = self.read()
        rows = self.rows(snapshot)
        self.assertEqual(set(rows), {"child-a", "child-b", "uncertain", "separator-prefix"})
        self.assertEqual([rows[thread]["name"] for thread in ("child-a", "child-b")],
                         ["Build_task-12345"] * 2)
        self.assertFalse(rows["uncertain"]["certain"])
        self.assertEqual(rows["uncertain"]["name"], "Uncertain")
        self.assertEqual(rows["separator-prefix"]["name"], "task")
        self.assertEqual(snapshot["sessions"], [
            {"id": "session", "name": "Theme_task", "at": self.timestamp, "outcome": "open"},
        ])

    def test_generic_and_invalid_task_paths_fall_back_for_rows_and_sessions(self):
        paths = [
            None, "", "/root", "root/task", "/Root/task", "/private-hierarchy/task",
            "/root/private-hierarchy//task", "/root/task/", "/root/../task",
            "/root/café/task", "/root/task space", "/root/task\n",
            "/root/" + "x" * 129 + "/task", "/root/" + "x" * 129,
            "/root/aGeNt", "/root/WoRkEr", "/root/DeFaUlT", "/root/sUbAgEnT",
            "/root/UnKnOwN", "/root/_--_",
        ]
        expected_rows = {}
        expected_sessions = {}
        for index, agent_path in enumerate(paths):
            for variant, role, root_label, child_label in (
                ("role", "Reviewer", "Reviewer", "Reviewer"),
                ("absent", None, "Main", "Agent"),
                ("invalid", "/private-hierarchy", "Main", "Agent"),
                ("separators", "_--_", "Main", "Agent"),
            ):
                root = f"root-{index}-{variant}"
                session = f"session-{index}-{variant}"
                child = f"child-{index}-{variant}"
                self.thread(root, session=session, agent_path=agent_path, role=role,
                            nickname="LegacyNick")
                self.thread(child, parent=root, agent_path=agent_path, role=role,
                            nickname="LegacyNick")
                self.turn(root, "open")
                self.turn(child, "open")
                expected_rows.update({root: root_label, child: child_label})
                expected_sessions[session] = root_label
        self.thread("uncertain", nickname="LegacyNick")
        self.turn("uncertain", "open")
        expected_rows["uncertain"] = "Agent"
        self.once()
        snapshot = self.read()
        self.assertEqual({row["thread"]: row["name"] for row in snapshot["rows"]},
                         expected_rows)
        self.assertEqual({entry["id"]: entry["name"] for entry in snapshot["sessions"]},
                         expected_sessions)

    def test_task_labels_support_absent_columns(self):
        self.thread("root", session="session", role="Reviewer", agent_path="/root/Root_task",
                    nickname="LegacyNick")
        self.thread("child", parent="root", nickname="LegacyNick")
        self.turn("root", "open")
        self.turn("child", "open")
        for column, root_label in (("agent_nickname", "Root_task"),
                                   ("agent_path", "Reviewer"), ("agent_role", "Main")):
            with self.subTest(column=column):
                self.state.execute(f"ALTER TABLE threads DROP COLUMN {column}")
                self.once()
                snapshot = self.read()
                self.assertEqual({row["thread"]: row["name"] for row in snapshot["rows"]},
                                 {"root": root_label, "child": "Agent"})
                self.assertEqual([entry["name"] for entry in snapshot["sessions"]], [root_label])

    def test_private_output_and_unsafe_directories(self):
        before = [path.read_bytes() for path in (self.state_path, self.history_path)]
        self.once()
        self.assertEqual(before, [path.read_bytes() for path in (self.state_path, self.history_path)])
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.snapshot.stat().st_mode), 0o600)
        self.assertEqual(self.output.stat().st_uid, os.getuid())
        self.assertEqual(self.snapshot.stat().st_uid, os.getuid())
        self.output.chmod(0o755)
        self.assertEqual(self.once(success=False).returncode, 1)
        self.output.chmod(0o700)
        target = self.base / "target"
        self.output.rename(target)
        self.output.symlink_to(target, target_is_directory=True)
        before = (target / "activity.json").stat()
        self.assertEqual(self.once(success=False).returncode, 1)
        after = (target / "activity.json").stat()
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))

    def test_lock_open_failure_returns_ordinary_error(self):
        self.output.mkdir(mode=0o700)
        lock = self.output / ".watch.lock"
        lock.symlink_to(self.base / "unused-lock")
        result = self.once(success=False)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "Could not access the feed directory or start its writer.\n")
        self.assertFalse(self.snapshot.exists())
        lock.unlink()
        self.once()

    def test_only_nonblocking_flock_contention_returns_busy(self):
        busy = "The feed already has a writer.\n"
        generic = "Could not access the feed directory or start its writer.\n"
        failures = [
            ("watch.fcntl.flock", errno.EAGAIN, 75, busy),
            ("watch.fcntl.flock", errno.EWOULDBLOCK, 75, busy),
            ("watch.fcntl.flock", errno.EACCES, 75, busy),
            ("watch.fcntl.flock", errno.EPERM, 1, generic),
            ("watch.fcntl.flock", errno.EIO, 1, generic),
            ("watch.Path.mkdir", errno.EAGAIN, 1, generic),
            ("watch.os.open", errno.EACCES, 1, generic),
        ]
        for operation, error, code, message in failures:
            with self.subTest(operation=operation, error=error):
                stderr = io.StringIO()
                with (patch.object(sys, "argv", self.command(once=True)[2:]),
                      patch(operation, side_effect=OSError(error, PRIVATE)),
                      contextlib.redirect_stderr(stderr)):
                    self.assertEqual(watch.main(), code)
                self.assertEqual(stderr.getvalue(), message)
                self.assertFalse(self.snapshot.exists())
        self.once()

    def test_missing_store_and_unsupported_schema(self):
        self.history_path.rename(self.base / "removed-history.sqlite")
        self.assertEqual(self.once(success=False).returncode, 1)
        self.assertFalse(self.history_path.exists())
        self.assertEqual(self.read(), {
            "version": 1, "sample": 0, "health": "error", "count": 0, "rows": [],
        })
        malformed = self.database(self.history_path, "CREATE TABLE thread_turns (id TEXT)")
        self.once(success=False)
        self.assertEqual(self.read()["health"], "error")
        self.assertEqual(malformed.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall(), [("thread_turns",)])

    def test_wal_late_commits_heartbeat_and_writer_exclusion(self):
        for db in (self.state, self.history):
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
        self.turn("late", "open")
        with self.running_watcher() as child:
            first = self.wait_for(child, lambda sample: sample["health"] == "ok")
            self.assertFalse(self.rows(first)["late"]["certain"])
            contender = self.once(success=False)
            self.assertEqual(contender.returncode, 75)
            self.assertEqual(contender.stderr, "The feed already has a writer.\n")
            self.state.execute("BEGIN IMMEDIATE")
            self.thread("late", session="late-session", nickname="\x1b[31m/unsafe")
            self.history.execute("BEGIN IMMEDIATE")
            self.item("late", "open", 2, "commandExecution", (self.timestamp + 1) * 1000)
            heartbeat = self.wait_for(child, lambda sample: sample["sample"] > first["sample"])
            self.assertEqual(heartbeat["health"], "ok")
            self.assertEqual(heartbeat["rows"], first["rows"])
            self.history.commit()
            updated = self.wait_for(
                child, lambda sample: self.rows(sample).get("late", {}).get("item") == "Command",
            )
            self.assertFalse(self.rows(updated)["late"]["certain"])
            self.state.commit()
            linked = self.wait_for(
                child, lambda sample: self.rows(sample).get("late", {}).get("certain") is True,
            )
            self.assertEqual(self.rows(linked)["late"]["session"], "late-session")
            self.turn("late", "complete", ordinal=3, status="completed")
            self.history.commit()
            self.wait_for(child, lambda sample: sample["health"] == "ok" and sample["count"] == 0)
        stopped = self.read()
        time.sleep(1.1)
        self.assertEqual(self.read(), stopped)
        self.once()
        restarted = self.read()
        self.assertEqual(restarted["health"], "ok")
        self.assertGreater(restarted["sample"], stopped["sample"])

    def test_atomic_replacement_failure_and_recovery(self):
        self.thread("root", session="root-session")
        self.turn("root", "first")
        with self.running_watcher() as child:
            first = self.wait_for(child, lambda sample: sample["health"] == "ok")
            replacement = self.base / "replacement.sqlite"
            self.database(replacement, "CREATE TABLE incompatible (id TEXT)").close()
            os.replace(replacement, self.history_path)
            failed = self.wait_for(child, lambda sample: sample["health"] == "error")
            self.assertGreaterEqual(failed["sample"], first["sample"])
            recovered = self.database(replacement, HISTORY_SCHEMA)
            recovered.execute(
                "INSERT INTO thread_turns VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("root", "replacement", None, "inProgress", self.timestamp, 1, None),
            )
            recovered.commit()
            recovered.close()
            os.replace(replacement, self.history_path)
            updated = self.wait_for(child, lambda sample: sample["health"] == "ok")
            self.assertEqual(self.rows(updated)["root"]["turn"], "replacement")
            self.assertEqual(self.rows(updated)["root"]["session"], "root-session")

    def test_oversize_sample_fails_without_partial_rows(self):
        for index in range(4000):
            self.turn(f"thread-{index:04}-" + "t" * 100, "x" * 128)
        self.once(success=False)
        failed = self.read()
        self.assertEqual((failed["health"], failed["sample"], failed["count"]), ("error", 0, 0))

    def test_recent_limit_archive_outcomes_and_safe_root_labels(self):
        for index in range(21):
            thread = f"root-{index:02}"
            self.thread(thread, session=f"session-{index:02}")
            self.turn(thread, "finished", status="completed", completed=self.timestamp + index - 30)
        self.thread("archive", session="discard-archive", archived=True)
        self.thread("archive-child", parent="archive")
        self.thread("archived-child", parent="root-01", archived=True)
        self.thread("unknown", nickname="Unknown")
        for thread in ("archive", "archive-child", "archived-child", "unknown"):
            self.turn(thread, "old", status="completed", completed=self.timestamp)

        self.thread("aux-root", session="session-01", nickname="LegacyNick", role="Auditor",
                    agent_path="/root/private-hierarchy/Root_audit")
        self.thread("child", parent="aux-root", nickname="Child")
        self.thread("grandchild", parent="child", nickname="Grandchild")
        self.turn("grandchild", "done", status="failed", completed=self.timestamp - 2)
        self.turn("child", "interrupted", status="interrupted", completed=self.timestamp - 2)
        self.turn("child", "zz-tie", ordinal=2, status="completed", completed=self.timestamp - 2)
        self.thread("failed-child", parent="root-02")
        self.turn("failed-child", "failed", status="failed", completed=self.timestamp - 1)
        self.turn("root-03", "seen", ordinal=2, status="completed", started=self.timestamp - 100_000)
        self.item("root-03", "seen", 1, "agentMessage", self.timestamp * 1000 + 999)
        self.item("root-03", "seen", 2, "agentMessage", (self.timestamp - 3) * 1000)
        self.turn("root-04", "seen", ordinal=2, status="failed", started=self.timestamp - 3)
        self.turn("root-05", "unsupported", ordinal=2, status="unknown", completed=self.timestamp)

        self.once()
        sessions = self.read()["sessions"]
        self.assertEqual(len(sessions), 20)
        self.assertEqual(sessions[:4], [
            {"id": "session-03", "name": "Main", "at": self.timestamp, "outcome": "seen"},
            {"id": "session-02", "name": "Main", "at": self.timestamp - 1, "outcome": "failed"},
            {"id": "session-01", "name": "Root_audit", "at": self.timestamp - 2,
             "outcome": "interrupted"},
            {"id": "session-04", "name": "Main", "at": self.timestamp - 3, "outcome": "seen"},
        ])
        self.assertEqual([entry["id"] for entry in sessions[4:]],
                         [f"session-{index:02}" for index in range(20, 4, -1)])
        self.assertEqual({entry["outcome"] for entry in sessions[4:]}, {"completed"})

    def test_recent_expiry_with_cached_data_and_no_writes(self):
        sample = 2_000_000_000
        self.thread("root", session="session", nickname="Root")
        self.turn("root", "done", status="completed", completed=sample - watch.RECENT_SECONDS + 1)
        self.thread("expired", session="expired")
        self.turn("expired", "done", status="completed", completed=sample - watch.RECENT_SECONDS)
        self.thread("future", session="future")
        self.turn("future", "done", status="completed", completed=sample + 60)
        self.commit_fixtures()
        store = watch.Store(self.home, self.db_dir)
        self.addCleanup(store.close)
        rows, opened, recent = store.poll(sample)
        self.assertEqual((rows, opened), ([], []))
        self.assertEqual([entry["id"] for entry in recent], ["session"])
        refreshed = store.refreshed
        self.assertEqual(store.poll(sample + 1), ([], [], []))
        self.assertEqual(store.refreshed, refreshed)

    def test_legacy_schema_disables_recent_with_either_column_missing(self):
        self.thread("root", session="session")
        self.turn("root", "open")
        self.once()
        modern = self.read()
        self.assertIn("sessions", modern)
        self.state.execute("ALTER TABLE threads DROP COLUMN archived")
        self.once()
        legacy = self.read()
        self.assertNotIn("sessions", legacy)
        self.assertEqual(legacy["rows"], modern["rows"])
        self.state.execute("ALTER TABLE threads ADD COLUMN archived INTEGER DEFAULT 0")
        self.history.execute("ALTER TABLE thread_turns DROP COLUMN completed_at")
        self.once()
        legacy = self.read()
        self.assertNotIn("sessions", legacy)
        self.assertEqual(legacy["rows"], modern["rows"])
        self.assertEqual(legacy["feed"], modern["feed"])

    def test_feed_identity_resolves_paths_and_stays_stable_across_writes(self):
        self.once()
        first = self.read()["feed"]
        expected = hashlib.sha256(b"\0".join(
            os.fsencode(path) for path in (self.home, self.db_dir, self.output)
        )).hexdigest()
        self.assertEqual(first, expected)
        for path in (self.home, self.db_dir, self.output):
            alias = self.base / "alias"
            alias.symlink_to(path, target_is_directory=True)
            paths = tuple(alias if original == path else original
                          for original in (self.home, self.db_dir, self.output))
            self.assertEqual(watch.feed_identity(*paths), expected)
            alias.unlink()
            paths = tuple(alias if original == path else original
                          for original in (self.home, self.db_dir, self.output))
            self.assertNotEqual(watch.feed_identity(*paths), expected)
        self.thread("root", session="session")
        self.turn("root", "open")
        self.once()
        self.assertEqual(self.read()["feed"], first)

    def test_encoding_prioritizes_rows_at_byte_boundary(self):
        sample, feed = self.timestamp, "a" * 64
        opened = [{"id": "open", "name": "Main", "at": sample, "outcome": "open"}]
        recent = [
            {"id": f"recent-{index}", "name": "Main", "at": sample - index,
             "outcome": "completed"}
            for index in range(2)
        ]
        row = {"thread": "root", "turn": "active", "session": "open", "certain": True,
               "name": "Main", "item": "Turn start", "at": sample}
        row_size = len(watch.json_bytes(row)) + 1
        rows = [row] * (watch.LIMIT // row_size - 3)
        padding = watch.LIMIT - len(watch.encode(sample, "ok", rows, feed, opened, recent[:1]))
        self.assertGreaterEqual(padding, 0)
        rows = [*rows[:-1], {**row, "turn": row["turn"] + "x" * padding}]
        encoded = watch.encode(sample, "ok", rows, feed, opened, recent)
        self.assertEqual(len(encoded), watch.LIMIT)
        self.assertEqual(json.loads(encoded)["rows"], rows)
        self.assertEqual(json.loads(encoded)["sessions"], opened + recent[:1])

        rows[-1]["turn"] += "x" * len(watch.json_bytes(recent[0]))
        self.assertEqual(json.loads(watch.encode(sample, "ok", rows, feed, opened, recent))[
            "sessions"], opened)
        rows[-1]["turn"] += "x" * len(watch.json_bytes(opened[0]))
        self.assertEqual(json.loads(watch.encode(sample, "ok", rows, feed, opened, recent))[
            "sessions"], [])
        rows[-1]["turn"] += "x" * (watch.LIMIT - len(watch.encode(sample, "ok", rows)))
        bare = watch.encode(sample, "ok", rows, feed, opened, recent)
        self.assertEqual(len(bare), watch.LIMIT)
        self.assertEqual(json.loads(bare)["rows"], rows)
        self.assertNotIn("feed", json.loads(bare))
        rows[-1]["turn"] += "x"
        with self.assertRaises(watch.FeedError):
            watch.encode(sample, "ok", rows, feed, opened, recent)

    def test_872_thread_cold_sample(self):
        for index in range(872):
            thread = f"synthetic-{index:04}"
            self.thread(thread, session=thread)
            for ordinal in range(1, 11):
                turn = f"turn-{ordinal}"
                status = "inProgress" if ordinal == 10 else "completed"
                self.turn(thread, turn, ordinal=ordinal, status=status)
                for item in range(1, 6):
                    self.item(thread, turn, item, "commandExecution", self.timestamp * 1000)
        self.commit_fixtures()
        start = time.perf_counter()
        self.once()
        elapsed = time.perf_counter() - start
        self.assertEqual(self.read()["count"], 872)
        print(f"872-thread cold CLI sample including startup and publication: {elapsed:.3f} s")


if __name__ == "__main__":
    unittest.main()
