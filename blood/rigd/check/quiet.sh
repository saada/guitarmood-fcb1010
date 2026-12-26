#!/bin/bash
# The timing of the Rust and the Blood `rigd run`, by turns, in real time with three amps at the rig's own block size and realtime
# priority: PYTHON=... bash quiet.sh SCRATCH (as box.sh wants it, plus t/di.f32). Under 3 minutes. It needs the machine for itself, so
# it refuses while the owner's rig is up or the load is over 3. Exit 0: within the limits; 1: not; 2: refused, nothing measured.
# CPUS=4-11: the CPU question instead. Both are held to those processors, all of one kind, so that who got a fast one doesn't decide
# it, only the CPU limit counts, and the heap calls aren't counted, because that takes time too. CONFIG=clean: one amp, for a single processor (CPUS=2, CPUS=4).
set -eu
s=$(cd "$1" && pwd) here=$(cd "$(dirname "$0")" && pwd)
# The rig's own block size, whatever it is by now; both hosts must have the same, or there's nothing to compare.
FRAMES=$(cd "$here/../../.." && "${PYTHON:-python3}" -c 'import qtractor_rig as q; a, b = q.QUANTUMS["rigd"], q.QUANTUMS["blood"]; assert a == b; print(a)')
export FRAMES
# The limits, written before the first run at this size (experiments D135); at 512 frames a cycle lasts 10.67 ms. LATE: cycles in which
# one of the clients wasn't done in time. WORST: ms from a client's wake-up to its end. WHOLE: from the cycle's start to the last
# client's end. CPU: Blood's against Rust's. HEAP: rigd's own calls in a cycle. Rust is held to the first three as well, and
# reported beside Blood: where it misses one, the limit stays.
export LATE=0 WORST=7 WHOLE=9 CPU=1.10 HEAP=0
export CYCLES=$((18 * 48000 / FRAMES)) # measured in each of the four runs: 18 s
busy() {
    if pgrep -ax 'rigd|qtractor' | grep -q ' run \|qtractor' || pgrep -x TONE3000 >/dev/null || pgrep -af '[g]uitarmood$' | grep -qv 'blood build'; then
        echo "refused: the owner's rig or GuitarMood is up"; exit 2
    fi
}
busy
read -r load _ </proc/loadavg
if [ "${load%.*}" -ge 3 ] && [ "$load" != 3.00 ]; then echo "refused: the load is $load, over 3"; exit 2; fi
clang -O2 -shared -fPIC -o "$s/t/heap.so" "$here/heap.c" -ldl
n=0
for w in rust blood blood rust; do
    busy
    n=$((n + 1)) preload=; [ $w = rust ] || [ -n "${CPUS-}" ] || preload=/t/heap.so
    echo "run $n, $w: load $(cut -d" " -f1 /proc/loadavg) before it"
    timeout 42 bash "$here/box.sh" "$s" env REALTIME=1 CPUS="${CPUS-}" FRAMES=$FRAMES RIGD_MAX_FRAMES=$FRAMES SETTLE=5 WARM=3 PROFILE=$CYCLES PRELOAD=$preload \
        bash /repo/blood/rigd/check/live.sh /$w /t/rig/${CONFIG:-all}.json /t/di.f32 /t/quiet-$n-$w $((25 * 48000 / FRAMES)) || { echo "run $n ($w) failed"; exit 1; }
done
echo "load $(cut -d" " -f1 /proc/loadavg) at the end; $FRAMES frames${CPUS:+, on processors $CPUS}"
rm -f "$s"/t/quiet-*/out.f32
"${PYTHON:-python3}" "$here/quiet.py" "$s"/t/quiet-{1-rust,4-rust,2-blood,3-blood}
