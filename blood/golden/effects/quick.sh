#!/bin/bash
# Builds the two sound libraries and compares them inside rigd: quick.sh SCRATCH. check-all builds rigd first ($RIGD).
set -eu
cd "$(dirname "$(realpath "$0")")/../.."
for p in rigfx dsp; do "$BLOOD" build $p --release --emit cdylib -o "$1/lib$p.so" >"$1/build" 2>&1 || { cat "$1/build"; exit 1; }; done
python3 golden/effects/quick.py "${RIGD:-../rig-host/target/release/rigd}" "$1/librigfx.so" "$1/libdsp.so" "$1"
