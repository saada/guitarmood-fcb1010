#!/bin/bash
# The libjack client on an audio server of its own, no devices: audio.sh SCRATCH. The recording it makes is compared inside.
set -eu
cd "$(dirname "$(realpath "$0")")/.."
"$BLOOD" build audio.main -o "$1/audio" >"$1/build" 2>&1 || { cat "$1/build"; exit 1; }
# A loaded machine can cost the private server a cycle, so it gets three tries, and the line says how many it took.
for try in 1 2 3; do
    code=0; bash audio/check.sh "$1/audio" "$1" >"$1/said" 2>&1 || code=$?
    [ $code != 0 ] || break
    grep '^audio:\|^takes:' "$1/said" || true
done
echo "a client, its callbacks and its recorder on a private server: exit $code on try $try of 3"
exit $code
