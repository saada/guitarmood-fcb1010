#!/bin/bash
# How long the worst cycle is, in real time with three amps at the rig's own block size and realtime priority, on an audio server of its own:
# bash worst.sh SCRATCH RIGD:ST[:HOOK]... SCRATCH as box.sh wants it, plus t/di.f32. RIGD is a program in SCRATCH, ST the shift in semitones
# (0, -4), HOOK a script in SCRATCH/t that live.sh runs once the rig is up. About 25 s each, one after the other. SECONDS_EACH=12 is measured.
# BUSY=6 plays endure.sh's events (presets, pedals, effects, takes) at six times the pace: an audio thread that waits for one of the
# plugin's shows as late cycles. Presets only load if SCRATCH/t/home/.config/TONE3000/Presets has some (a copy of that folder, never the settings).
# It needs the machine for itself, so it refuses while the owner's rig is up or anything else is busy.
set -eu
s=$(cd "$1" && pwd) here=$(cd "$(dirname "$0")" && pwd); shift
export FRAMES=${FRAMES:-512}
sec=${SECONDS_EACH:-12}; cycles=$((sec * 48000 / FRAMES)); outs=
if [ -n "${AWAKE-}" ]; then # cores that never sleep deeper than this many us, as rigd itself can ask (experiments D156)
    exec 4>/dev/cpu_dma_latency; python3 -c 'import os, struct; os.write(4, struct.pack("i", int(os.environ["AWAKE"])))'
fi
quiet_now() { # under 20 % of the whole processor in two seconds, a desktop and no build: the load average is minutes behind
    local a b; read -r -a a </proc/stat; sleep 2; read -r -a b </proc/stat
    local all=0 i; for i in 1 2 3 4 5 6 7 8; do all=$((all + b[i] - a[i])); done
    [ $((100 * (all - (b[4] - a[4]) - (b[5] - a[5])))) -lt $((20 * all)) ]
}
presses=(); [ -z "${BUSY-}" ] || mapfile -t presses < <(python3 "$here/endure.py" events $(((sec + 4) * BUSY * 48000 / FRAMES)) | awk -F: -v b="$BUSY" '{ print int($1 / b) + 10 ":" $2 }')
for v in "$@"; do
    IFS=: read -r rigd st hook <<<"$v"
    for _ in $(seq 15); do quiet_now && break; done
    quiet_now || { echo "refused: something else is using the processor"; exit 2; }
    n=1; while [ -e "$s/t/worst-$rigd$st${hook:+-$hook}${AWAKE:+-awake$AWAKE}-$n" ]; do n=$((n + 1)); done; out=worst-$rigd$st${hook:+-$hook}${AWAKE:+-awake$AWAKE}-$n
    timeout $((sec + 46)) bash "$here/box.sh" "$s" env REALTIME=1 CPUS="${CPUS-}" FRAMES=$FRAMES RIGD_MAX_FRAMES=$FRAMES SETTLE=3 WARM=2 PROFILE=$cycles HOOK="${hook:+/t/$hook}" \
        bash /repo/blood/rigd/check/live.sh "/$rigd" "/t/rig/${CONFIG:-all}.json" /t/di.f32 "/t/$out" $(((sec + 4) * 48000 / FRAMES)) "5:F07D01$(printf %02X $((64 + st)))F7" ${presses[@]+"${presses[@]}"} || { echo "$out failed"; tail -5 "$s/t/$out/err"; exit 1; }
    rm -f "$s/t/$out/out.f32"; outs="$outs $s/t/$out"
done
python3 "$here/worst.py" $outs
