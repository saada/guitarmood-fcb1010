#!/bin/bash
# Five minutes of the Blood `rigd run` in real time, three amps on 1,024 frames at the rig's own priority, on a server of its own:
# PYTHON=... bash endure.sh SCRATCH [rust]. A preset every 3 s on each amp by turns, every effect on and off, a retune and back,
# two takes started and stopped. It refuses (exit 2) while the owner's rig is up or the load is 3 or more.
set -eu
s=$(cd "$1" && pwd) here=$(cd "$(dirname "$0")" && pwd) who=${2:-blood}
# The limits, written before the first run (experiments D135). LATE: cycles in which one of rigd's clients wasn't done in time.
# HEAP: rigd's own heap calls in a cycle. GROW: bytes; the least that rigd itself held in the last minute against the least in
# the second. One state.json's text (its length changes with what's on) is under 4 KB, so that's no growth.
export LATE=0 HEAP=0 GROW=4096 CYCLES=${CYCLES:-14063}
if pgrep -ax 'rigd|qtractor' | grep -q ' run \|qtractor' || pgrep -x TONE3000 >/dev/null || pgrep -af '[g]uitarmood$' | grep -qv 'blood build'; then
    echo "refused: the owner's rig or GuitarMood is up"; exit 2
fi
read -r load _ </proc/loadavg
if [ "${load%.*}" -ge 3 ]; then echo "refused: the load is $load, not under 3"; exit 2; fi
clang -O2 -shared -fPIC -o "$s/t/heap.so" "$here/heap.c" -ldl
out=/t/endure-$who
"${PYTHON:-python3}" "$here/endure.py" events "$CYCLES" >"$s/t/events"
preload=; [ "$who" = rust ] || preload=/t/heap.so
# shellcheck disable=SC2046 # one word an event
timeout 420 bash "$here/box.sh" "$s" env REALTIME=1 FRAMES=1024 RIGD_MAX_FRAMES=1024 SETTLE=8 WARM=3 PROFILE="$CYCLES" PROFILE_LIMIT=360 \
    PRELOAD=$preload HELD=1 bash /repo/blood/rigd/check/live.sh "/$who" /t/rig/all.json /t/di.f32 "$out" $((CYCLES + 300)) $(cat "$s/t/events") \
    || echo "the run ended with $?"
rm -f "$s$out/out.f32"
"${PYTHON:-python3}" "$here/endure.py" judge "$s$out" "$s/t/events"
