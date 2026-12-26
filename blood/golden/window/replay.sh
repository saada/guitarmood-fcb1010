#!/bin/bash
# replay.sh SCRATCH: builds the window library and replays every bridge's golden steps through it.
cd "$(dirname "$(realpath "$0")")/../.." || exit 1
"$BLOOD" build window --emit cdylib -o "$1/libgmblood.so" || exit 1
bad=0 said=()
for f in golden/window/replay_*.py; do
    TZ=America/New_York PYTHONDONTWRITEBYTECODE=1 python3 "$f" "$1/libgmblood.so" >"$1/out" 2>&1 || { bad=1; cat "$1/out"; }
    said+=("$(basename "$f" .py | cut -c 8-): $(tail -n 1 "$1/out")")
done
printf '%s; ' "${said[@]}"
echo
exit $bad
