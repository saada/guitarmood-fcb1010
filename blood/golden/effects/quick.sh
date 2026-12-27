#!/bin/bash
# The effects as rigd's bus plays them, on four seconds of made-up guitar: quick.sh SCRATCH.
set -eu
cd "$(dirname "$(realpath "$0")")/../.."
"$BLOOD" build host.plugin.main --release -o "$1/plug" >"$1/build" 2>&1 || { cat "$1/build"; exit 1; }
cc -shared -fPIC -O2 -o "$1/echo.clap" host/plugin/golden/echo.c -lpthread  # a made-up amp for the bus to play
python3 golden/effects/quick.py "$1/plug" "$1"
