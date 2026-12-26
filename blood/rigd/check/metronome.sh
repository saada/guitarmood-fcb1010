#!/bin/bash
# The metronomes of two rigds with the same lines on stdin, recorded side by side by the Rust rigd's bus and compared bit by bit.
# On an audio server of its own, without devices: bash metronome.sh RIGD_RUST RIGD_BLOOD SCRATCH
set -eu
rust=$(realpath "$1") blood=$(realpath "$2") dir=$(mktemp -d "$3/click.XXXXXX") here=$(realpath "$(dirname "$0")")
python=${PYTHON:-python3} server= pids=; trap 'kill $pids 2>/dev/null; wait $pids 2>/dev/null; kill $server 2>/dev/null || true' EXIT
. "$here/../../audio/private.sh"
mkdir "$dir/rigd"
echo '{"plugin":"","guitar_port":"","out_ports":["",""],"seq_client":"rigd-click-test","record_dir":"'"$dir"'","ccs":{"control_channel":0,"select":81,"tuner_mute":29,"harmony":25},"instances":[]}' >"$dir/rigd/config.json"
"$rust" run "$dir/rigd/config.json" --silent >"$dir/run" 2>&1 & pids=$!
for _ in $(seq 100); do grep -q 'Ctrl+C stops' "$dir/run" && break; sleep 0.1; done
"$python" "$here/metronome.py" "$rust" "$blood" "$dir"
