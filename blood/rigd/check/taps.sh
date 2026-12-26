#!/bin/bash
# What the doctor's two taps on the sound (app/silence.blood) cost the rig: rigd at the rig's own block size and realtime priority, without them,
# with them, with them, without them, 18 s each, on an audio server of its own in the box. PYTHON=... bash taps.sh SCRATCH [rust|blood]: SCRATCH as
# quiet.sh wants it, plus t/guitarmood. Under 3 minutes. Exit 0: within the limits; 1: not; 2: refused, nothing measured.
set -eu
s=$(cd "$1" && pwd) which=${2:-rust} here=$(cd "$(dirname "$0")" && pwd)
FRAMES=$(cd "$here/../../.." && "${PYTHON:-python3}" -c 'import qtractor_rig as q; print(q.QUANTUMS["rigd"])')
export FRAMES
# The limits, written before the first run (experiments D146). LATE, WORST and WHOLE are quiet.sh's own, for the runs with the taps. TAPS: what the
# two may use together, in % of a core (D64 found 0.5 for Python's). MORE: how much longer the median whole cycle may get, in ms.
export LATE=0 WORST=7 WHOLE=9 TAPS=2 MORE=0.3 CYCLES=$((18 * 48000 / FRAMES))
busy() {
    if pgrep -ax 'rigd|qtractor' | grep -q ' run \|qtractor' || pgrep -x TONE3000 >/dev/null; then echo "refused: a rig is up"; exit 2; fi
    read -r load _ </proc/loadavg
    if [ "${load%.*}" -ge 3 ]; then echo "refused: the load is $load, over 3"; exit 2; fi
}
busy
n=0
for w in off on on off; do
    n=$((n + 1)) taps=; [ $w = off ] || taps=/t/guitarmood
    echo "run $n, taps $w: load $(cut -d" " -f1 /proc/loadavg) before it"
    timeout 42 bash "$here/box.sh" "$s" env REALTIME=1 TAPS=$taps FRAMES=$FRAMES RIGD_MAX_FRAMES=$FRAMES SETTLE=5 WARM=3 PROFILE=$CYCLES \
        bash /repo/blood/rigd/check/live.sh /$which /t/rig/all.json /t/di.f32 /t/taps-$n-$w $((25 * 48000 / FRAMES)) || { echo "run $n failed"; exit 1; }
done
rm -f "$s"/t/taps-*/out.f32
"${PYTHON:-python3}" "$here/taps.py" "$s"/t/taps-{1-off,4-off,2-on,3-on}
