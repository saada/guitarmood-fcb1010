#!/usr/bin/env bash
# D77: the SHORT preview offscreen, no rig, no display, no call to Google (GUITARMOOD_YOUTUBE_STATUS).
# Usage: experiments/d77/snapshots.sh BENCH_COPY OUT_DIR
#   BENCH_COPY: a copy of qc_bench.py's OUT_DIR (its freeze and clean cases; an upload.json in each Take
#   gives the synthetic song a title). Writes OUT_DIR/{fail,ok}-{900x600,1920x1080}.png and takes-900x600.png.
set -euo pipefail
bench=$1 out=$2
mkdir -p "$out" "$out/yt-empty"
cd "$(dirname "$0")/../../guitarmood"
snap() {  # case size png [VAR=value ...]
  local home=$bench/$1 size=$2 png=$3
  shift 3
  env GUITARMOOD_NO_RIG=1 GUITARMOOD_SILENCE=0 GUITARMOOD_NO_COVERS=1 GUITARMOOD_MIDI_SOURCE=true \
      GUITARMOOD_CAPTURE_SOURCE="cat /dev/null" QT_QPA_PLATFORM=offscreen GUITARMOOD_SNAPSHOT="$png,$size" \
      GUITARMOOD_SNAPSHOT_MS=2500 GUITARMOOD_YOUTUBE="$out/yt-empty" GUITARMOOD_YOUTUBE_STATUS="Signed in: Guitar channel" \
      SHORTS_SECTION="$home/shorts/section.json" SHORTS_RECORDS="$home/records" "$@" \
      timeout 60 uv run guitarmood >/dev/null 2>&1
}
take() { ls -d "$bench/$1"/shorts/takes/*/2*/ | head -1; }
for size in 900x600 1920x1080; do
  snap freeze "$size" "$out/fail-$size.png" GUITARMOOD_SHORT="$(take freeze)" GUITARMOOD_SHORT_CONFIRM=1
  snap clean "$size" "$out/ok-$size.png" GUITARMOOD_SHORT="$(take clean)"
done
snap clean 900x600 "$out/takes-900x600.png" GUITARMOOD_PANEL=takes
ls "$out"/*.png
