#!/bin/bash
# One rigd plays a guitar file, in the box: live.sh RIGD CONFIG GUITAR.f32 OUT CYCLES [CYCLE:HEX...]. OUT is a new folder: out.f32
# (what the speakers got), run (the log), state.json as it was at the end, states (every one it had), code.
# With FREEWHEEL set (to the seconds a cycle may take) no cycle is ever late, on however busy a machine: for comparing the sound.
set -eu
rigd=$1 cfg=$2 guitar=$3 out=$4 cycles=$5; shift 5
rm -rf "${out:?}"; mkdir -p "$out/rigd"; dir=$(mktemp -d /tmp/live.XXXXXX) server= pids=
trap 'kill $pids $server 2>/dev/null || true' EXIT
. /repo/blood/audio/private.sh
export HOME=/t/home PIPEWIRE_LATENCY=${FRAMES:-1024}/48000 PIPEWIRE_QUANTUM=${FRAMES:-1024}/48000
[ -z "${FREEWHEEL-}" ] || export GUITAR_WAITS=${PACE:-5} PIPEWIRE_PROPS='{ node.group = pipewire.freewheel }'
seq=rigd-test-${out##*/}
python3 - "$cfg" "$out/rigd/config.json" "$seq" <<'PY'
import json, sys
c = json.load(open(sys.argv[1]))
c.pop("guitar_ports", None)
c |= {"guitar_port": "guitar:out", "out_ports": ["listener:in_l", "listener:in_r"], "seq_client": sys.argv[3], "record_dir": sys.argv[2].rsplit("/", 2)[0]}
json.dump(c, open(sys.argv[2], "w"))
PY
mkfifo "$dir/go"
[ -z "${EARS-}" ] || export GUITAR_HOLDS=$dir/hold
/guitar "$guitar" "$out/out.f32" "$cycles" "$seq" "$@" <"$dir/go" >"$out/guitar" 2>&1 & hands=$!; pids=$hands
exec 3>"$dir/go"
until grep -q ready "$out/guitar"; do sleep 0.05; done
env STALL=${STALL-} LD_PRELOAD=${PRELOAD-} HEAP_LOG="$out/heap" ${HELD:+HEAP_HELD="$out/held"} taskset -c "${CPUS:-0-$(($(nproc --all) - 1))}" "$rigd" run "$out/rigd/config.json" ${ARGS-} >"$out/run" 2>"$out/err" & rig=$!; pids="$pids $rig"
for _ in $(seq 300); do grep -q 'Ctrl+C stops' "$out/run" && break; kill -0 $rig || break; sleep 0.1; done
if [ -n "${TAPS-}" ]; then # the doctor's two taps (app/silence.blood), as GuitarMood runs them beside the rig
    for w in in out; do "$TAPS" doctor tap $w >"$out/tap-$w" 2>"$out/tap-$w.err" & pids="$pids $!"; done
fi
taps() { cat /proc/[0-9]*/stat 2>/dev/null | grep -E '\((pw-record|guitarmood)\)' || true; }
sleep "${SETTLE:-3}" # TONE3000 loads its preset
( last=; while sleep 0.02; do now=$(cat "$out/rigd/state.json" 2>/dev/null) || continue
    [ "$now" = "$last" ] || { echo "$now"; last=$now; }; done ) >"$out/states" & pids="$pids $!"
[ -z "${EARS-}" ] || { python3 /repo/blood/rigd/check/live_ears.py "$out/rigd/ears.sock" "$out" "$dir/hold" & pids="$pids $!"; }
date +%T.%N >"$out/when"; echo go >&3
if [ -n "${PROFILE-}" ]; then # after a warm-up: every client's times in PROFILE cycles, and the CPU rigd used meanwhile
    sleep "${WARM:-5}"; cat /proc/$rig/stat >"$out/stat-from"; taps >"$out/taps-from"; date +%s.%N >"$out/span"
    timeout "${PROFILE_LIMIT:-60}" pw-profiler -J -n "$PROFILE" >"$out/profile" 2>"$out/profiler" || true
    cat /proc/$rig/stat >"$out/stat-to"; taps >"$out/taps-to"; date +%s.%N >>"$out/span"
fi
[ -z "${INSTR-}" ] || { sleep "${WARM:-5}"; /t/instr $rig "$INSTR" >"$out/instr" || true; } # what it does in that many seconds, in instructions (instr.c)
until grep -q done "$out/guitar"; do kill -0 $hands; sleep 0.05; done
date +%T.%N >>"$out/when"; sleep 0.5
cp "$out/rigd/state.json" "$out/state.json" || true
cat /proc/$rig/stat >"$out/stat" || true
kill -INT $rig; code=0; wait $rig || code=$?
exec 3>&-; echo $code >"$out/code"; cp "$dir/server.log" "$out/server"; ls "$out/rigd" >"$out/left"
