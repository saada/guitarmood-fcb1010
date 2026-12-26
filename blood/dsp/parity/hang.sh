#!/bin/bash
# A Blood library whose shifter never returns, in the real `rigd run` with both Blood libraries on: rigd must end itself, start
# again in Rust without either, and stay up. bash hang.sh RIGD DSP_THAT_HANGS.so LIBRIGFX.so PLUGIN.clap SCRATCH
# On an audio server of its own, with a made-up CLAP plugin (blood/host/plugin/golden/echo.c) and its own sequencer name.
set -eu
rigd=$(realpath "$1") dsp=$(realpath "$2") fx=$(realpath "$3") clap=$(realpath "$4") dir=$(mktemp -d "$5/hang.XXXXXX")
effects=$HOME/Music/fcb-rig/rigd/config.json
mkdir "$dir/rigd"; echo 'gain 1.0' >"$dir/state"
python3 -I - "$effects" "$clap" "$dir" <<'PY'
import json, sys
fx, clap, d = sys.argv[1:]
json.dump({"plugin": clap, "guitar_port": "", "out_ports": ["", ""], "seq_client": "rigd-hang-test", "record_dir": d, "downshift": "rigd",
           "ccs": {"control_channel": 0, "select": 81, "tuner_mute": 29, "harmony": 25}, "fx": json.load(open(fx))["fx"],
           "instances": [{"name": "heavy", "role": "heavy", "channel": 0, "tail_channel": 8, "state": d + "/state"}]}, open(d + "/rigd/config.json", "w"))
PY
server= run=; trap 'kill $run $server 2>/dev/null || true' EXIT
. "$(dirname "$0")/../../audio/private.sh"
export RIGD_FX_LIB=$fx RIGD_DSP_LIB=$dsp
starts=0
while :; do # systemd's Restart=on-abnormal, three starts at most
    starts=$((starts + 1)); [ $starts -le 3 ] || { echo "FAIL: a loop"; exit 1; }
    "$rigd" run "$dir/rigd/config.json" --silent >"$dir/run$starts" 2>&1 & run=$!
    t=$(date +%s%N) code=up
    for _ in $(seq 300); do grep -q 'Ctrl+C stops' "$dir/run$starts" && break; kill -0 $run 2>/dev/null || break; sleep 0.1; done
    for _ in $(seq 40); do kill -0 $run 2>/dev/null || { code=0; wait $run 2>/dev/null || code=$?; break; }; sleep 0.1; done # 4 s of playing
    echo "start $starts: $(grep -c 'from Blood' "$dir/run$starts" || true) libraries, exit code: $code, after $(((($(date +%s%N) - t)) / 1000000)) ms"
    grep -i 'blood\|stuck' "$dir/run$starts" | sed "s|$dir|DIR|g; s|/[^ ]*/|.../|g" || true
    [ $code != up ] || break
done
kill $run; code=0; wait $run || code=$?
[ $starts = 2 ] && [ $code = 0 ] && ! grep -q 'from Blood' "$dir/run2" && echo "PASS: up again in Rust at the second start, and stopped when asked" || { echo FAIL; exit 1; }
