#!/bin/bash
# The live side in Blood on an audio server of its own (private.sh): bash blood/audio/check.sh AUDIO SCRATCH
set -eu
audio=$(realpath "$1") dir=$(mktemp -d "$2/audio.XXXXXX")
trap 'kill $server 2>/dev/null || true' EXIT
server=; . "$(dirname "$0")/private.sh"
timeout 30 "$audio" live "$dir" >"$dir/out" 2>&1 & client=$!
for _ in $(seq 200); do grep -q '^waiting\|^audio:' "$dir/out" && break; sleep 0.1; done
kill $server
code=0; wait $client || code=$?
cat "$dir/out"
exit $code
