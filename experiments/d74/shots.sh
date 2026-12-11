#!/bin/sh
# D74: SHORTS and TODAY'S PLAN offscreen, no rig, on copies of the Shorts folder (render_fixture.py):
# the owner's files as they are, after the rescore with D71's notes, a new user, a plan paused by a
# restart, and a finished plan (simulated passes), at 900x600 and 1920x1080. Writes only under $OUT
# (default /tmp/d74-render) and the PNGs beside it.
#   sh experiments/d74/shots.sh [OUT]
OUT=${1:-/tmp/d74-render}
HERE=$(cd "$(dirname "$0")" && pwd)
for v in real rescored new paused done; do
  python3 "$HERE/render_fixture.py" "$OUT/$v" $v >/dev/null || exit 1
done
cd "$HERE/../../guitarmood" || exit 1
shot() {  # panel size png section
  GUITARMOOD_HISTORY=$OUT/history GUITARMOOD_ONBOARDING=$OUT/onboarding.json GUITARMOOD_DROPS=$OUT/drops.jsonl \
  GUITARMOOD_RESCORE=0 GUITARMOOD_SILENCE=0 GUITARMOOD_REMOTE_HOST=127.0.0.1 GUITARMOOD_REMOTE_PORT=0 GUITARMOOD_REMOTE_CACHE=$OUT/remote \
  GUITARMOOD_FCB_SETUP=$OUT/fcb-setup.json SHORTS_SECTION=$4 GUITARMOOD_PANEL=$1 GUITARMOOD_NO_RIG=1 GUITARMOOD_NO_COVERS=1 \
  GUITARMOOD_MIDI_SOURCE="head -2 tests/fixtures/fcb-live.log" QT_QPA_PLATFORM=offscreen GUITARMOOD_SNAPSHOT=$3,$2 \
  OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 chrt -i 0 nice -n 19 timeout 120 uv run --quiet guitarmood 2>&1 | grep -iv warning | tail -3
}
for size in 900x600 1920x1080; do
  for v in real rescored new paused done; do
    shot shorts $size "$OUT/shorts-$v-$size.png" "$OUT/$v/section.json"
    shot plan $size "$OUT/plan-$v-$size.png" "$OUT/$v/section.json"
  done
done
ls "$OUT"/*.png
