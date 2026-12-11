#!/usr/bin/env bash
# D74: the phone page's TODAY'S PLAN card, served by phone_page.py from the render fixtures (shots.sh
# makes them first) on localhost, shot by headless Chrome at a phone's size (390 CSS px wide, 2x).
#   experiments/d74/phone_shots.sh [FIXTURES_DIR]   (default /tmp/d74-render; PNGs land there)
set -euo pipefail
base=${1:-/tmp/d74-render}
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
tmp=$(mktemp -d /tmp/d74-phone-XXXX)
quiet=(env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1 chrt -i 0 nice -n 19)
token=d74-screenshot-token
pids=()
trap 'for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done; wait 2>/dev/null; rm -rf "$tmp"' EXIT

serve() {  # STATE PORT
  "${quiet[@]}" uv run --quiet --project "$repo/guitarmood" python "$here/phone_page.py" "$base/$3/section.json" "$2" "$token" 60 "$1" &
  pids+=($!)
  for _ in $(seq 80); do
    curl -sf "http://127.0.0.1:$2/api/state?t=$token" -o /dev/null && return 0
    sleep 0.5
  done
  echo "server on $2 never answered" >&2; exit 1
}
shot() {  # NAME PORT (a profile each: a second Chrome on one profile hands off and shoots nothing)
  rm -f "$base/$1.png"
  "${quiet[@]}" timeout 60 google-chrome-stable --headless=new --no-first-run --no-default-browser-check --disable-gpu \
    --user-data-dir="$tmp/chrome-$1" --hide-scrollbars --force-device-scale-factor=2 --window-size=390,1100 \
    --virtual-time-budget=4000 --screenshot="$base/$1.png" "http://127.0.0.1:$2/?t=$token" >/dev/null 2>&1 || true
  [ -s "$base/$1.png" ] && echo "$base/$1.png" || echo "$1.png: none" >&2
}
serve running 18174 rescored
shot phone-plan-running 18174
serve done 18175 done
shot phone-plan-done 18175
