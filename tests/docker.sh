#!/bin/sh
set -eu

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

[ "$#" -eq 3 ] || fail "Usage: sh tests/docker.sh CANDIDATE ROLLBACK REX"
for path in "$@"; do
    case "$path" in
        /*) ;;
        *) fail "Expected an absolute path: $path" ;;
    esac
done
candidate=$1
rollback=$2
rex=$3
[ -x "$rex" ] && [ -f "$rex" ] || fail "Rex is not an executable file: $rex"
[ -f "$candidate/tests/docker_probe.py" ] || fail "Missing candidate Docker probe"
command -v docker >/dev/null || fail "Docker is required"

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
stage=$(mktemp -d)
name=rex-minions-"${stage##*.}"
image="$name:probe"
volume="$name-data"
container=
image_built=
volume_created=

cleanup() {
    status=$?
    trap - EXIT INT TERM
    set +e
    if [ -n "$container" ]; then
        if [ "$status" -ne 0 ]; then
            docker logs "$container" >&2
        fi
        docker rm -f "$container" >/dev/null
    fi
    if [ -n "$volume_created" ]; then
        docker volume rm "$volume" >/dev/null
    fi
    if [ -n "$image_built" ]; then
        docker image rm "$image" >/dev/null
    fi
    rm -rf "$stage"
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Image tags must be lowercase.
image=$(printf '%s' "$image" | tr '[:upper:]' '[:lower:]')
mkdir -m 0755 "$stage/build" "$stage/current" "$stage/rollback"
cp "$script_dir/Dockerfile" "$stage/build/Dockerfile"
cp "$rex" "$stage/build/rex"

stage_plugin() {
    source=$1
    target=$2
    cp "$source/example/init.lua" "$target/init.lua"
    for file in minions.lua activity.lua panel.lua watch.py; do
        cp "$source/$file" "$target/$file"
    done
    chmod 0644 "$target/"*
}
stage_plugin "$candidate" "$stage/current"
stage_plugin "$rollback" "$stage/rollback"

docker build --platform linux/amd64 --tag "$image" "$stage/build"
image_built=1
version=$(docker run --rm --platform linux/amd64 --network none "$image" version)
printf '%s\n' "$version"
printf '%s\n' "$version" | grep -Fx 'rex 1.1.0-preview.3' >/dev/null
printf '%s\n' "$version" | grep -Fx 'api: revision 65 (supports 0 to 65)' >/dev/null

docker volume create "$volume" >/dev/null
volume_created=1
docker run --rm --platform linux/amd64 --network none --user 0:0 \
    --mount "type=volume,src=$volume,dst=/data" --entrypoint /bin/sh "$image" -eu -c '
    mkdir -m 0700 /data/home /data/current /data/rollback
    chmod 0700 /data
    chown 10001:10001 /data /data/home /data/current /data/rollback
'

check_network() {
    network=$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$container")
    [ "$network" = none ] || fail "Unexpected container network mode: $network"
}

start_server() {
    release=$1
    restore=$2
    container="$name-$release"
    docker run --detach --platform linux/amd64 --name "$container" --init \
        --network none --stop-signal SIGTERM --stop-timeout 30 \
        --mount "type=volume,src=$volume,dst=/data" \
        --mount "type=bind,src=$stage/$release,dst=/plugin,readonly" \
        --volume "$candidate/tests:/tests:ro" \
        "$image" server run --config /plugin/init.lua \
        --listen unix:///data/rex.sock --state-dir "/data/$release" --restore="$restore"
    check_network
}

probe() {
    printf 'Running Docker probe phase %s\n' "$1"
    docker exec "$container" /usr/bin/python3 -B /tests/docker_probe.py "$1"
}

identity() {
    docker inspect --format '{{.Id}} {{.State.StartedAt}}' "$container"
}

stop_server() {
    docker stop --signal SIGTERM --timeout 30 "$container" >/dev/null
    state=$(docker inspect --format '{{.State.Status}} {{.State.ExitCode}} {{.State.OOMKilled}}' "$container")
    [ "$state" = 'exited 0 false' ] || fail "Unexpected stopped container state: $state"
    docker rm "$container" >/dev/null
    container=
}

start_server current true
probe cold
before=$(identity)
docker restart --signal SIGTERM --timeout 30 "$container" >/dev/null
until=$(($(date +%s) + 1))
after=$(identity)
printf 'Before restart %s\nAfter restart  %s\n' "$before" "$after"
[ "${before%% *}" = "${after%% *}" ] || fail "Container ID changed during restart"
[ "${before#* }" != "${after#* }" ] || fail "Container StartedAt did not change"

# Docker may replay the initial start event, before the restart's die event.
events=$(docker events --since "${before#* }" --until "$until" \
    --filter type=container --filter "container=${after%% *}" \
    --format '{{.Action}} {{index .Actor.Attributes "exitCode"}} {{index .Actor.Attributes "signal"}}')
printf '%s\n' "$events"
printf '%s\n' "$events" | awk '
    $1 == "kill" && $2 != "15" && $2 != "SIGTERM" { invalid = 1 }
    $1 == "oom" { invalid = 1 }
    $1 == "die" { if (++dies != 1 || $2 != "0") invalid = 1 }
    $1 == "start" && dies { if (++starts != 1) invalid = 1 }
    END { exit (invalid || dies != 1 || starts != 1) }
' || fail "Expected a clean die event followed by one start during restart"

check_network
probe restored
stop_server
start_server rollback false
probe rollback
stop_server
printf 'Docker restart and rollback probes passed\n'
