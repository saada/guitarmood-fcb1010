#!/bin/bash
# Five minutes of the Blood `rigd run` in real time, three amps at the rig's own block size and priority, on a server of its own:
# PYTHON=... bash endure.sh SCRATCH [blood|rust]. Without a name both, one after the other (12 minutes). A preset every
# 3 s on each amp by turns, every effect on and off, a retune and back, two takes started and stopped. It refuses (exit 2) while the owner's rig is up or the load is 3 or more.
set -eu
s=$(cd "$1" && pwd) here=$(cd "$(dirname "$0")" && pwd)
if [ $# = 1 ]; then
    bad=0
    for w in blood rust; do
        for _ in $(seq 24); do # the load of the first run itself has to fade
            code=0; bash "$0" "$1" $w || code=$?
            [ $code = 2 ] && [ $w = rust ] || break
            sleep 5
        done
        [ $code != 2 ] || exit 2
        [ $code = 0 ] || bad=1
    done
    exit $bad
fi
who=$2
# The rig's own block size, whatever it is by now; both hosts must have the same, or there's nothing to compare.
FRAMES=$(cd "$here/../../.." && "${PYTHON:-python3}" -c 'import qtractor_rig as q; a, b = q.QUANTUMS["rigd"], q.QUANTUMS["blood"]; assert a == b; print(a)')
export FRAMES
# The limits, written before the first run (experiments D135). LATE: cycles in which one of rigd's clients wasn't done in time.
# WORST: ms from a client's wake-up to its end. WHOLE: from the cycle's start to the last client's end. Rust is held to the same.
# HEAP: rigd's own heap calls in a cycle. GROW: bytes; the least that rigd itself held in the last minute against the least in
# the second. One state.json's text (its length changes with what's on) is under 4 KB, so that's no growth.
export LATE=0 WORST=7 WHOLE=9 HEAP=0 GROW=4096 CYCLES=${CYCLES:-$((300 * 48000 / FRAMES))}
if pgrep -ax 'rigd|qtractor' | grep -q ' run \|qtractor' || pgrep -x TONE3000 >/dev/null || pgrep -af '[g]uitarmood$' | grep -qv 'blood build'; then
    echo "refused: the owner's rig or GuitarMood is up"; exit 2
fi
read -r load _ </proc/loadavg
if [ "${load%.*}" -ge 3 ]; then echo "refused: the load is $load, not under 3"; exit 2; fi
echo "$who, $FRAMES frames, $CYCLES cycles, load $load before it"
clang -O2 -shared -fPIC -o "$s/t/heap.so" "$here/heap.c" -ldl
out=/t/endure-$who
"${PYTHON:-python3}" "$here/endure.py" events "$CYCLES" >"$s/t/events"
preload=; [ "$who" = rust ] || preload=/t/heap.so
# shellcheck disable=SC2046 # one word an event
timeout 420 bash "$here/box.sh" "$s" env REALTIME=1 FRAMES=$FRAMES RIGD_MAX_FRAMES=$FRAMES SETTLE=8 WARM=3 PROFILE="$CYCLES" PROFILE_LIMIT=360 \
    PRELOAD=$preload HELD=1 bash /repo/blood/rigd/check/live.sh "/$who" /t/rig/all.json /t/di.f32 "$out" $((CYCLES + 7 * 48000 / FRAMES)) $(cat "$s/t/events") \
    || echo "the run ended with $?"
echo "load $(cut -d" " -f1 /proc/loadavg) at the end"
rm -f "$s$out/out.f32"
"${PYTHON:-python3}" "$here/endure.py" judge "$s$out" "$s/t/events"
