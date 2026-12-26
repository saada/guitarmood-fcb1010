#!/bin/bash
# The timing of the Rust and the Blood `rigd run`, by turns, in real time with three amps on 1,024 frames, at the rig's own
# realtime priority: PYTHON=... bash quiet.sh SCRATCH (as box.sh wants it, plus t/di.f32). Under 3 minutes. It needs the machine for itself,
# so it refuses while the owner's rig is up or the load is over 3. CPUS=4-11: only on those
# processors, all of one kind, so that who got a fast one doesn't decide the CPU numbers. Exit 0: within the limits; 1: not; 2: refused, nothing measured.
set -eu
s=$(cd "$1" && pwd) here=$(cd "$(dirname "$0")" && pwd)
# The limits, written before the first run (experiments D135). LATE: cycles in which a client of Blood's wasn't done in time.
# WORST: ms from a client's wake-up to its end; a cycle lasts 21.3. CPU: Blood's against Rust's. HEAP: rigd's own calls in a cycle.
export LATE=0 WORST=10 CPU=1.10 HEAP=0
export CYCLES=850 # measured in each of the four runs: 18 s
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
    n=$((n + 1)) preload=; [ $w = rust ] || preload=/t/heap.so
    timeout 42 bash "$here/box.sh" "$s" env REALTIME=1 CPUS="${CPUS-}" FRAMES=1024 RIGD_MAX_FRAMES=1024 SETTLE=5 WARM=3 PROFILE=$CYCLES PRELOAD=$preload \
        bash /repo/blood/rigd/check/live.sh /$w /t/rig/all.json /t/di.f32 /t/quiet-$n-$w 1150 || { echo "run $n ($w) failed"; exit 1; }
done
"${PYTHON:-python3}" "$here/quiet.py" "$s"/t/quiet-{1-rust,4-rust,2-blood,3-blood}
