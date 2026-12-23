#!/bin/sh
set -eu

repo=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
temp=$(mktemp -d /tmp/minions-feed.XXXXXXXX)
pid=
cleanup() {
    if [ -n "$pid" ]; then
        kill "$pid" 2>/dev/null || :
        wait "$pid" || :
        if kill -0 "$pid" 2>/dev/null; then
            echo "Disposable Rex server is still running" >&2
            return 1
        fi
    fi
    rm -rf -- "$temp"
    test ! -e "$temp"
}
trap 'cleanup || exit 1' EXIT
trap 'exit 1' HUP INT TERM

mkdir "$temp/home"
endpoint="unix://$temp/socket"
cleanenv() { env -i HOME="$temp/home" PATH="$PATH" "$@"; }
rx() { cleanenv rex -S "$endpoint" --autostart=false "$@"; }

path="$temp/activity.json"
cp "$repo/activity.lua" "$repo/tests/feed.lua" "$temp/"
printf '%s\n' 'rex.plugin { name = "feed_test", module = "feed" }' > "$temp/init.lua"

env -i HOME="$temp/home" PATH="$PATH" rex server run --listen "$endpoint" --state-dir "$temp/state" \
    --restore=false --config "$temp/init.lua" > "$temp/server.log" 2>&1 &
pid=$!
ready=false
for i in $(seq 1 60); do
    if rx block types 2>/dev/null | grep -q 'local\.minions\.feed_test.*available'; then
        ready=true
        break
    fi
    sleep .1
done
if [ "$ready" = false ]; then
    tail -30 "$temp/server.log" >&2
    exit 1
fi

session=$(rx new feed-test --shell=none -- /bin/sleep 120)
anchor=$(rx block list -s "$session" | awk 'NR==2 {print $2}')
first=$(rx block new -s "$session" -b "$anchor" local.minions.feed_test "{\"path\":\"$path\"}")
second=$(rx block new -s "$session" -b "$anchor" local.minions.feed_test "{\"path\":\"$path\"}")
test "$first" != "$second"

check() {
    args=$(printf '{"case":"%s","now":%s,"status":"%s"}' "$1" "$2" "$3")
    rx block call -s "$session" -b "$first" check "$args" > "$temp/first.json"
    rx block call -s "$session" -b "$second" check "$args" > "$temp/second.json"
    cleanenv python3 - "$temp/first.json" "$temp/second.json" "$1" "$3" <<'PY'
import json
import sys
from pathlib import Path

first, second, case, status = sys.argv[1:]
results = [json.loads(Path(path).read_text()) for path in (first, second)]
assert results[0] == results[1], f"{case}: readers disagree"
assert results[0]["status"] == status, f"{case}: wrong status"
PY
}

publish() {
    (umask 077 && cat > "$temp/next.json")
    mv "$temp/next.json" "$path"
}

check initial 105 error
publish <<'JSON'
{"version":1,"sample":100,"health":"ok","count":6,"rows":[
{"thread":"same-prefix-B","turn":"turn","session":"same-session-B","certain":true,"name":"Main","item":"Turn start","at":42},
{"thread":"z-recent","turn":"turn","session":"same-session-A","certain":true,"name":"Agent","item":"Message","at":100},
{"thread":"c-unknown","turn":"turn","session":"","certain":false,"name":"Agent","item":"Other","at":0},
{"thread":"b-future","turn":"turn","session":"same-session-A","certain":true,"name":"Agent","item":"Tool","at":102},
{"thread":"same-prefix-A","turn":"turn","session":"same-session-A","certain":true,"name":"Main","item":"Command","at":45},
{"thread":"a-quiet","turn":"turn","session":"same-session-B","certain":true,"name":"Agent","item":"File change","at":44}
]}
JSON
cp "$path" "$temp/good.json"
check fresh 105 ok
check stale 106 stale
check fresh 105 ok
check future 99 error
check fresh 105 ok

cleanenv python3 - "$temp/good.json" <<'PY' | publish
import json
import sys
from pathlib import Path

snapshot = json.loads(Path(sys.argv[1]).read_text())
snapshot["rows"].append({**snapshot["rows"][0], "turn": "different-turn"})
snapshot["count"] += 1
print(json.dumps(snapshot))
PY
check duplicate 105 error
printf '{' | publish
check malformed 105 error
printf '%s' '{"version":2,"sample":105,"health":"ok","count":0,"rows":[]}' | publish
check incompatible 105 error
printf '%s' '{"version":1,"sample":100,"health":"error","count":0,"rows":[]}' | publish
check failed 105 error
rm "$path"
check missing 105 error
printf '%s' '{"version":1,"sample":105,"health":"ok","count":0,"rows":[]}' | publish
check empty 105 ok

cleanenv python3 - "$temp/home" <<'PY'
import json
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

home = Path(sys.argv[1])
sessions = home / "sessions"
sessions.mkdir()
rollout = sessions / "fixture.jsonl"
rollout.write_text(json.dumps({
    "type": "session_meta",
    "payload": {"id": "fixture-root", "session_id": "fixture-session"},
}) + "\n")

with closing(sqlite3.connect(home / "state_5.sqlite")) as state, state:
    state.executescript("""
        CREATE TABLE threads (
            id TEXT PRIMARY KEY, rollout_path TEXT, agent_nickname TEXT,
            agent_role TEXT, source TEXT
        );
        CREATE TABLE thread_spawn_edges (child_thread_id TEXT, parent_thread_id TEXT);
    """)
    state.execute("INSERT INTO threads VALUES (?, ?, NULL, NULL, ?)",
                  ("fixture-root", str(rollout), "cli"))

now = int(time.time())
with closing(sqlite3.connect(home / "thread_history_1.sqlite")) as history, history:
    history.executescript("""
        CREATE TABLE thread_turns (
            thread_id TEXT, turn_id TEXT, status TEXT,
            started_at INTEGER, rollout_ordinal INTEGER
        );
        CREATE TABLE thread_items (
            thread_id TEXT, turn_id TEXT, item_type TEXT,
            completed_at_ms INTEGER, rollout_ordinal INTEGER
        );
    """)
    history.execute("INSERT INTO thread_turns VALUES (?, ?, 'inProgress', ?, 1)",
                    ("fixture-root", "fixture-turn", now - 2))
    history.execute("INSERT INTO thread_items VALUES (?, ?, 'commandExecution', ?, 2)",
                    ("fixture-root", "fixture-turn", (now - 1) * 1000))
PY

cleanenv python3 -B "$repo/watch.py" --once --home "$temp/home" \
    --db-dir "$temp/home" --directory "$temp"
sample=$(cleanenv python3 - "$path" <<'PY'
import json
import sys
from pathlib import Path

print(json.loads(Path(sys.argv[1]).read_text())["sample"])
PY
)
check watcher "$sample" ok
cleanup
trap - EXIT
echo 'PASS: two Rex readers and synthetic watcher snapshot'
