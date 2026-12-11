#!/usr/bin/env bash
# D67: GuitarMood's PHONE card and the phone page, rendered with no rig and no display, at idle priority.
#  1. GuitarMood offscreen (GUITARMOOD_NO_RIG, no pedal events) on the made-up Shorts folder
#     (fixture.py), the remote on localhost: the card, and the page as it looks with the rig off.
#  2. live_page.py: the page with a stand-in router whose Practice is looping (the rig "live").
# Headless Chrome opens the page at a phone's size (390x844 CSS px, 2x).
#   experiments/d67/shots.sh OUT_DIR
set -euo pipefail
out=${1:-/tmp/d67-shots}
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
tmp=$(mktemp -d /tmp/d67-shots-XXXX)
mkdir -p "$out"
quiet=(env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1 chrt -i 0 nice -n 19)
token=d67-screenshot-token
pids=()
trap 'for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done; wait 2>/dev/null; rm -rf "$tmp"' EXIT

up() {  # PORT PID: wait for the server
  for _ in $(seq 80); do
    kill -0 "$2" 2>/dev/null || { echo "server on $1 exited" >&2; exit 1; }
    curl -sf "http://127.0.0.1:$1/api/state?t=$token" -o /dev/null && return 0
    sleep 0.5
  done
  echo "server on $1 never answered" >&2; exit 1
}
shot() {  # NAME WxH PORT URL-suffix
  "${quiet[@]}" timeout 60 google-chrome-stable --headless=new --no-first-run --no-default-browser-check --disable-gpu \
    --user-data-dir="$tmp/chrome" --hide-scrollbars --force-device-scale-factor=2 --window-size="$2" \
    --timeout=3000 --screenshot="$out/$1.png" "http://127.0.0.1:$3/?t=$token$4" >/dev/null 2>&1 || true
  [ -s "$out/$1.png" ] && echo "$1.png" || echo "$1.png: none" >&2
}

section=$("${quiet[@]}" uv run --quiet --project "$repo/guitarmood" python "$here/fixture.py" "$tmp/fx")
(cd "$repo/guitarmood" && exec "${quiet[@]}" env GUITARMOOD_NO_RIG=1 GUITARMOOD_MIDI_SOURCE="sleep 120" QT_QPA_PLATFORM=offscreen \
  GUITARMOOD_DROPS="$tmp/drops.jsonl" GUITARMOOD_FCB_SETUP="$tmp/fcb-setup.json" GUITARMOOD_GUITARS="$tmp/guitars" \
  GUITARMOOD_YOUTUBE="$tmp/youtube" GUITARMOOD_SILENCE=0 GUITARMOOD_NO_COVERS=1 SHORTS_SECTION="$section" SHORTS_NO_WORKER=1 \
  GUITARMOOD_REMOTE=1 GUITARMOOD_REMOTE_HOST=127.0.0.1 GUITARMOOD_REMOTE_PORT=18079 GUITARMOOD_REMOTE_TOKEN=$token \
  GUITARMOOD_REMOTE_CACHE="$tmp/cache" GUITARMOOD_PANEL=phone GUITARMOOD_SNAPSHOT="$out/guitarmood-phone-card.png,1200x800" \
  GUITARMOOD_SNAPSHOT_MS=40000 uv run --quiet guitarmood) &
pids+=($!)
up 18079 "${pids[-1]}"
shot phone-rig-off 390,844 18079 ""

(cd "$repo" && exec "${quiet[@]}" uv run --quiet --project guitarmood python "$here/live_page.py" 18080 $token 60) &
pids+=($!)
up 18080 "${pids[-1]}"
shot phone-practice 390,844 18080 ""
shot phone-practice-full 390,2300 18080 ""
shot phone-takes 390,844 18080 "#takes"
wait "${pids[0]}" || true  # GuitarMood saves its card and exits
ls -la "$out"
