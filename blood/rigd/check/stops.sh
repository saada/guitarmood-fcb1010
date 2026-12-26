#!/bin/bash
# stop.sh in the box, with the threads' stacks of every stop that hangs: [STOPS=30] [SEED=1] bash stops.sh SCRATCH [blood|rust]
set -eu
s=$(cd "$1" && pwd) here=$(cd "$(dirname "$0")" && pwd) who=${2:-blood}
out=$s/t/stop-$who; rm -f "$out/hung"
bash "$here/box.sh" "$s" env CPUS="${CPUS-}" STOPS="${STOPS:-30}" SEED="${SEED:-1}" LIMIT="${LIMIT:-4}" FRAMES="${FRAMES:-512}" REALTIME="${REALTIME-}" NO_WP="${NO_WP-}" DEAD="${DEAD-}" PRELOAD="${PRELOAD-}" STALL="${STALL-}" STALL_FROM="${STALL_FROM-}" \
    bash /repo/blood/rigd/check/stop.sh "/$who" "/t/rig/${CONFIG:-all}.json" /t/di.f32 "/t/stop-$who" & box=$!
while kill -0 $box 2>/dev/null; do
    if [ -s "$out/hung" ]; then
        pid=$(pgrep -f "^/$who run /t/stop-$who/" | head -1) || pid=
        ( [ -n "$pid" ] || exit 0; top -H -b -n 2 -d 0.5 -p "$pid" | awk '/^top/ {n++} n == 2' | sed -n 7,18p; for t in /proc/"$pid"/task/*; do echo "${t##*/} $(cat "$t/comm") $(cat "$t/wchan") $(ps -L -o tid=,cls=,rtprio= -p "$pid" | awk -v t="${t##*/}" '$1 == t {print $2, $3}')"; done; timeout 14 gdb -batch -iex 'set debuginfod enabled off' -iex 'set sysroot /' -p "$pid" "$s/$who" -ex 'thread apply all bt 14' 2>&1 ) >>"$out/hang-$(cat "$out/hung")" || true
        rm -f "$out/hung"
    fi
    sleep 0.2
done
wait $box
