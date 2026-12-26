#!/bin/bash
# Plays through JACK on an audio server of its own, with no devices (blood/audio/private.sh), and checks that mpv is
# linked to the output it was told and moves on. bash blood/learning/play/check.sh PLAY SCRATCH
set -eu
play=$(realpath "$1") here=$(dirname "$(realpath "$0")") dir=$(mktemp -d "$2/play.XXXXXX")
. "$here/../../audio/private.sh"
trap 'kill $server 2>/dev/null || true' EXIT
cp "$dir/jack.conf" "$dir/client.conf"
ffmpeg -loglevel error -f lavfi -i "sine=330:r=48000:d=6" -ac 1 "$dir/song.wav"
cat >"$dir/case.json" <<JSON
{"playback": {"record": "$dir/song.wav", "cue": 1.0, "end": 2.0, "speed": 0.8, "gain_db": -6.0, "looped": true, "paused": false, "stems": [], "main": 1.0},
 "args": ["--ao=jack", "--jack-name=Practice", "--jack-port=Nowhere", "--jack-autostart=no"], "env": ["PIPEWIRE_QUANTUM=256/48000"],
 "steps": [{"wait_ms": 500}, {"wait_ms": 500}, {"wait_ms": 1500, "speed": 1.0}, {"wait_ms": 500}]}
JSON
timeout 30 "$play" "$dir/case.json" "$dir/mpv.sock" >"$dir/out" 2>&1 & client=$!
sleep 2
pw-link -l >"$dir/links" 2>&1 || true
code=0; wait $client || code=$?
cat "$dir/out" "$dir/links"
[ "$code" = 0 ] && [ "$(grep -c '^at ' "$dir/out")" = 4 ] && grep -q 'Practice:out_0' "$dir/links" && [ ! -e "$dir/mpv.sock" ]
