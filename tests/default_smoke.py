"""Exercise default watcher packaging on isolated Rex API 65 servers."""

from contextlib import ExitStack, contextmanager
import json
from pathlib import Path
import sys
import tempfile
import time

from block_smoke import FLAVOR, Lab, until
from picker_smoke import publish, row


HOME_HINT = "Check server HOME"
PYTHON_HINT = "Check Minions Python"
HELPER_HINT = "Check Minions watch.py"
HISTORY_ERROR = "History unavailable"
HINTS = (HOME_HINT, PYTHON_HINT, HELPER_HINT)
TASK = "Collect inputs"


def marker(path, signal):
    # Record either direct execution or execution by a Python interpreter.
    output = json.dumps(str(signal))
    path.write_text(
        "#!/bin/sh\n"
        "'''exec' /usr/bin/python3 \"$0\" \"$@\"\n"
        "' '''\n"
        "import sys\n"
        f"with open({output}, 'a') as log:\n"
        "    log.write(repr(sys.argv[1:]) + '\\n')\n"
    )
    path.chmod(0o700)


def fingerprint(path):
    stat = path.stat()
    return path.read_bytes(), stat.st_mtime_ns, stat.st_ctime_ns


@contextmanager
def sandbox(name):
    with tempfile.TemporaryDirectory(prefix="minions-default-", dir="/tmp") as directory:
        root = Path(directory)
        try:
            with ExitStack() as stack:
                lab = Lab(root, stack)
                lab.default_feed = Path(lab.env["HOME"]) / ".rex-minions" / "activity.json"
                lab.default_feed.parent.mkdir(mode=0o700)
                lab.signal = root / "unexpected-execution"
                marker(root / "watch.py", lab.signal)
                yield lab
                assert not lab.signal.exists(), name
        except Exception as error:
            log = root / "rex.log"
            messages = [line for line in log.read_text().splitlines()
                        if "WARN" in line or "ERROR" in line] if log.exists() else []
            raise AssertionError("\n".join([f"Scenario: {name}", *messages])) from error


def panel(lab, expected, *, options=None, absent=()):
    if options is None:
        block = lab.rx("block", "new", *lab.target(lab.anchor), FLAVOR).strip()
    else:
        block = lab.new(**options)
    lab.resize(block, 80, 24)
    unrelated = tuple(hint for hint in HINTS if hint not in expected)
    lab.frame(block, *expected,
              absent=(str(lab.root), "PRIVATE", *unrelated, *absent))
    return block


def close(lab, block):
    lab.rx("block", "close", "-s", lab.session, block)


def fixture(lab, path):
    now = int(time.time())
    publish(lab, now, [("sample-session", "Sample session", 0, "open")],
            rows=[row("lake-row", "sample-session", now)], path=path)


def external_options():
    with sandbox("external panels and invalid inputs") as lab:
        python = lab.root / "PRIVATE-python"
        marker(python, lab.signal)
        lab.env["MINIONS_PYTHON"] = str(python)
        lab.server()
        assert not lab.signal.exists() and not lab.default_feed.exists()

        for options in ({"external": True},
                        {"external": True, "path": str(lab.default_feed)},
                        {"path": str(lab.feed)}, {"path": ""}, {"path": "relative.json"}):
            close(lab, panel(lab, (HISTORY_ERROR,), options=options))
        assert not lab.default_feed.exists() and not lab.feed.exists()

        fixture(lab, lab.default_feed)
        fixture(lab, lab.feed)
        for options in ({"external": True},
                        {"external": True, "path": str(lab.default_feed)},
                        {"path": str(lab.feed)}):
            close(lab, panel(lab, (TASK, "1 recent"), options=options))
        for path in ("", "relative.json"):
            close(lab, panel(lab, (HISTORY_ERROR,), options={"path": path}, absent=(TASK,)))

        # Executable inputs are read-only paths even when one is the standard feed.
        for path in (lab.feed, lab.default_feed):
            marker(path, lab.signal)
        fingerprints = {path: fingerprint(path) for path in (lab.feed, lab.default_feed)}
        blocks = [panel(lab, (HISTORY_ERROR,), options=options) for options in (
            {"path": str(lab.feed)}, {"external": True},
            {"external": True, "path": str(lab.default_feed)})]
        # Wait through a poll so delayed processing is covered as well.
        time.sleep(1.1)
        for block in blocks:
            lab.frame(block, HISTORY_ERROR, absent=HINTS)
            close(lab, block)
        assert all(fingerprint(path) == before for path, before in fingerprints.items())
        assert list(lab.feed.parent.iterdir()) == [lab.feed]
        assert list(lab.default_feed.parent.iterdir()) == [lab.default_feed]
    print("PASS: external panels and invalid paths never launch a helper")


def managed_options():
    with sandbox("managed panels") as lab:
        launches = lab.root / "managed-launches"
        marker(lab.root / "watch.py", launches)
        lab.server()
        assert not launches.exists() and not lab.default_feed.exists()
        arguments = repr(["--directory", str(lab.default_feed.parent)])
        for count, options in enumerate((None, {"path": str(lab.default_feed)}), 1):
            block = panel(lab, ("Retrying Minions",), options=options)
            until("managed helper arguments", lambda: launches.read_text().splitlines() if launches.exists() else [],
                  lambda lines: lines == [arguments] * count)
            close(lab, block)
        assert not lab.default_feed.exists()
    print("PASS: omitted path and exact default path launch with the validated directory")


def failure_probe(path, body):
    path.write_text(body + "\n" + path.read_text())


def prerequisites():
    for kind, hint in (("PYTHON", PYTHON_HINT), ("WATCHER", HELPER_HINT)):
        faults = ("missing", "directory", "relative",
                  "non-executable" if kind == "PYTHON" else "unreadable")
        for fault in faults:
            with sandbox(f"{kind} {fault}") as lab:
                private = lab.root / "PRIVATE-prerequisite"
                if fault == "directory":
                    private.mkdir()
                if fault in ("non-executable", "unreadable"):
                    private.write_text("test")
                    private.chmod(0o400)
                override = "PRIVATE-relative" if fault == "relative" else str(private)
                lab.env[f"MINIONS_{kind}"] = override
                prepare = None
                if fault == "unreadable":
                    # Simulate a permission denial even if the server runs as root.
                    prepare = lambda path: failure_probe(path, f"""
local open = io.open
local io = setmetatable({{}}, {{ __index = io }})
io.open = function(path, ...)
    if path == {json.dumps(str(private))} then error("PRIVATE read denied") end
    return open(path, ...)
end
""")
                lab.server(prepare=prepare)
                close(lab, panel(lab, (hint,)))
                close(lab, panel(lab, (hint,), options={"path": str(lab.default_feed)}))
                for options in ({"external": True}, {"external": True, "path": str(lab.default_feed)},
                                {"path": str(lab.feed)}, {"path": ""}, {"path": "relative.json"}):
                    close(lab, panel(lab, (HISTORY_ERROR,), options=options))
    print("PASS: fixed prerequisite hints, no override fallback and external isolation")


def symlinks_and_manual_feed():
    with sandbox("symlink prerequisites") as lab:
        launches = lab.root / "managed-launches"
        marker(lab.root / "watch.py", launches)
        for option, target in (("PYTHON", Path(sys.executable)), ("WATCHER", lab.root / "watch.py")):
            link = lab.root / f"PRIVATE-link-{option}"
            link.symlink_to(target)
            lab.env[f"MINIONS_{option}"] = str(link)
        lab.server()
        close(lab, panel(lab, ("Retrying Minions",)))
        assert launches.exists()

    with sandbox("empty environment overrides use defaults") as lab:
        launches = lab.root / "managed-launches"
        marker(lab.root / "watch.py", launches)
        lab.env.update(MINIONS_PYTHON="", MINIONS_WATCHER="")
        lab.server()
        close(lab, panel(lab, ("Retrying Minions",)))
        assert launches.exists()

    with sandbox("missing default helper with manual feed") as lab:
        (lab.root / "watch.py").unlink()
        lab.server()
        close(lab, panel(lab, (HELPER_HINT,)))
        fixture(lab, lab.default_feed)
        block = panel(lab, (TASK, "1 recent"))
        lab.frame(block, TASK, "Updates paused", absent=HINTS)
        lab.default_feed.write_text("{")
        lab.frame(block, TASK, HISTORY_ERROR, absent=HINTS)
    print("PASS: symlink targets, healthy manual feed and retained stale rows")


def lookup_failures():
    for lookup, hint in (("home_dir", HOME_HINT), ("script_dir", HELPER_HINT)):
        for result in ('error("PRIVATE lookup failed")', 'return "PRIVATE-relative"', 'return ""'):
            with sandbox(f"{lookup} {result}") as lab:
                def prepare(path):
                    failure_probe(path, f"""
local fs = setmetatable({{ {lookup} = function() {result} end }}, {{ __index = rex.fs }})
local rex = setmetatable({{ fs = fs }}, {{ __index = rex }})
""")
                    if lookup == "home_dir":
                        plugin = path.read_text()
                        path.write_text(plugin.replace("rex.block_type {", """
local function register(spec)
    local create = spec.create
    spec.create = function(block)
        block.state.scope_path = "/PRIVATE-prior-feed"
        block.state.scope_feed = string.rep("a", 64)
        block.state.scope_kind = "session"
        block.state.scope_id = "PRIVATE-prior-session"
        block.cache.trusted = { rows = {{ name = "PRIVATE-prior-row" }} }
        return create(block)
    end
    spec.methods = {
        cleared = function(block)
            return {
                ok = block.state.scope_path == nil and block.state.scope_feed == nil
                    and block.state.scope_kind == "all" and block.state.scope_id == nil
                    and block.cache.trusted == nil
            }
        end
    }
    rex.block_type(spec)
end
register {""", 1))
                lab.server(prepare=prepare)
                fixture(lab, lab.feed)
                block = panel(lab, (hint,), absent=("Session unavailable", TASK))
                if lookup == "home_dir":
                    state = lab.rx("block", "call", *lab.target(block), "cleared")
                    assert json.loads(state) == {"ok": True}, state
                close(lab, block)
                close(lab, panel(lab, (TASK, "1 recent"), options={"path": str(lab.feed)}))
    print("PASS: protected home and script lookup, prior state clearing and absolute external reads")


if __name__ == "__main__":
    external_options()
    managed_options()
    prerequisites()
    symlinks_and_manual_feed()
    lookup_failures()
